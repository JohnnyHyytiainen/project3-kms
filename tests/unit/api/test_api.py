# test_api.py - Tester för API't i kms.api.main. Använder TestClient och nätverk behövs ej.
#
# Appen testas genom HTTP exakt så som en klient ser den med:
# Statuskod och svarets form i JSON.
# DEL 1 + 2 startar ALDRIG appen. TestClient utan ett with-statement kör inte lifespan.
# Där byts beroenden ut med app.dependency_overrides som är FastAPIs eget sätt.
#
# DEL 3 startar appen med ett with-statement. Uppstarten har ingen Depends, använder monkeypatch här.
#
#
# DEL 1: Validering av frågan - Statuskod 422
# A1: Tom q ger 422 och felet SKA peka på q
# B1: Saknat q ger 422, samma plats som A1 MEN annan orsak(Q finns inte ALLS)!
# C1: K ett steg UTANFÖR gränserna, 0 och 21 ska ge statuskod 422 och felet ska peka på k(Så kallad gränsvärdesanalys)
#
# DEL 2: Svar genom endpointen - Statuskod 200
# A2: k precis INNANFÖR gränserna 1 och 20, ger kod 200 och  k når ChromaDB som n_results.
# B2: Formen på svaret, det som en klient läser: question, hits och varje träffs fält.
#
# DEL 3: Uppstarten(Lifespan) - with TestClient(app) som startar appen.
# A3: En saknad samling stoppar startern.
# B3: En LYCKAD start ska lägga klienterna på app.state och köra kontrollen mot Grunden. Avslutet ska stänga rerankers klient.
#
# DEL 4: /ask - Frågan i bodyn som JSON, svaret går genom svarsmodellen
# A4: Svaret är modellens text, och källorna är träffarna ur Postgres.
# B4: Tom och saknad fråga ger 422, och felet pekar på question i bodyn.
# C4: k ett steg UTANFÖR gränserna, 0 och 21, ger 422 och felet pekar på k i bodyn.
# D4: k precis INNANFÖR gränserna, 1 och 20, ska ge 200 och ChromaDB får alltid RERANK_CANDIDATES som n_results.
# E4: Källorna följer omrankarens ordning, och k bestämmer hur många dom är.
#
# Del 5: API key + status code 401.
# A5: saknar, fel och inget ASCII format, nyckeln ger 401 på /search+ask endpoint, request når aldrig ens fram till ChromaDB
# B5: /health-endpoint är öppen och ska svara utan behov av nyckel.
# C5: Azure ska anropa /health endpoint varje 10sek, logfire visar riktiga anrop endast

#
# Del 6: Kurserna
# A6: /courses ska lämnar ut kurserna ur beroendet i samma ordning
# B6: Okänd kurs ska ge statuskod 422 på /search-endpoint och /ask-endpoint, felet namnger kursen och query ska aldrig nå Chroma
# C6: Kända ska nå Chroma som filter genom /search och /ask endpoint.
#
# Del 7: /quiz - En kurs och kanske ett ämne in, frågor med facit och källor ut
# A7: Med ämne: varje fråga får rätt källa i omrankarens ordning, och alla fyra alternativ.
# B7: Utan ämne: källan är en slumpad chunk ur Postgres, Chroma får ingen fråga.
# C7: Tomt ämne, antal utanför gränserna och ett okänt språk ger 422 som pekar på fältet.
#
# Del 8: /exam/question och /exam/grade - En öppen fråga ut, sedan det skrivna svaret in
# A8: Med ämne: frågan får rätt källa i omrankarens ordning, och sökningen gäller kursen.
# B8: Ingen fråga från modellen ger None på både frågan och källan.
# C8: Källans text ur Postgres, frågan och svaret når modellen, och omdömet kommer ut.
# D8: En källa som saknas ger 404.
# E8: Ett tomt svar och ett tecken över gränsen ger 422 som pekar på answer.
# F8: Historiken når modellen, och ett okänt omdöme i den ger 422.
# G8: Utan kurs söker både quizet och förhöret i alla kurser.

import json
from types import SimpleNamespace

import pytest
from chromadb.errors import NotFoundError
from fastapi.testclient import TestClient
import httpx2

from kms.api.dependencies import (
    get_chroma_collection,
    get_course_tags,
    get_embedding_client,
    get_reranker_client,
    get_session,
)
from kms.api.main import app
from kms.config import settings
from kms.embedding.constants import COLLECTION_NAME, EMBEDDING_DIM, EMBEDDING_MODEL
from kms.retrieval.rerank import RERANK_CANDIDATES
from exam_fakes import exam_model
from search_fakes import FakeClient, FakeCollection, FakeSession, make_chunk
from kms.generation.agent import answer_agent
from kms.generation.exam import grade_agent, question_agent
from kms.generation.quiz import quiz_agent
from pydantic_ai.models.test import TestModel
from quiz_fakes import make_question, quiz_model

# Nyckel ur conftest.py via Settings.
AUTH_HEADERS = {"X-API-Key": settings.KMS_API_KEY}


# ====== Fixtures: Attrapper(mocks/stubs) som svarar, och klienten som använder dem med utbytta beroenden ======
def unused_dependency():
    """
    A stand-in for dependencies the request never gets to use.
    FastAPI still calls it before q is validated, therefore it has to exist.
    """
    return None


def reversed_scores(request: httpx2.Request) -> httpx2.Response:
    """
    A stand-in for Grundens own /rerank endpoint.
    The last text gets the highest score,
    this way the rerankers order is the reverse of Chromas order.
    """
    texts = json.loads(request.content)["texts"]
    scored = [{"index": i, "score": i / len(texts)} for i in range(len(texts))]
    return httpx2.Response(200, json=scored)


@pytest.fixture
def client():
    """
    A TestClient without lifespan with all three dependencies replaced.
    The overrides are cleared afterwards so they never leak into another test.
    """
    app.dependency_overrides[get_session] = unused_dependency
    app.dependency_overrides[get_embedding_client] = unused_dependency
    app.dependency_overrides[get_chroma_collection] = unused_dependency
    app.dependency_overrides[get_reranker_client] = unused_dependency
    app.dependency_overrides[get_course_tags] = unused_dependency
    yield TestClient(app, headers=AUTH_HEADERS)
    app.dependency_overrides.clear()


@pytest.fixture
def fakes():
    """
    One chunk, and the three stand-ins that lead up to it and the rerankers client.
    The test gets the same instance as answering_client, so it's possible to inspect what was sent.
    """
    chunk = make_chunk(0, "The silver layer holds cleaned data.")
    return SimpleNamespace(
        chunk=chunk,
        session=FakeSession([chunk]),
        openai_client=FakeClient(),
        collection=FakeCollection(ids=[str(chunk.vector_id)], distances=[0.12]),
        # Kurser som get_course_tags lämnar ut, sorterade
        course_tags=["ai_ops", "python", "sql_analytics"],
        # MockTransport används istället för riktiga requests mot ett API.
        rerank_client=httpx2.Client(
            base_url="http://rerank.test",
            transport=httpx2.MockTransport(reversed_scores),
        ),
    )


@pytest.fixture
def answering_client(fakes):
    """
    A TestClient without lifespan where the dependencies hand out the fakes.
    It is cleared afterwards, the same way as client.
    """
    app.dependency_overrides[get_session] = lambda: fakes.session
    app.dependency_overrides[get_embedding_client] = lambda: fakes.openai_client
    app.dependency_overrides[get_chroma_collection] = lambda: fakes.collection
    app.dependency_overrides[get_reranker_client] = lambda: fakes.rerank_client
    app.dependency_overrides[get_course_tags] = lambda: fakes.course_tags
    yield TestClient(app, headers=AUTH_HEADERS)
    app.dependency_overrides.clear()


# ========== DEL 1: VALIDERING AV FRÅGAN - STATUSKOD 422 ==========
#
# A1: Validering (Statuskod: 422)
def test_empty_q_returns_422(client):
    response = client.get("/search", params={"q": ""})

    assert response.status_code == 422
    # Felet ska ENDAST gälla q och INGET annat. Statuskod 422 kan lika gärna komma från k
    error = response.json()["detail"][0]
    assert error["loc"] == ["query", "q"]


# B1: Validering (Statuskod: 422 fast annan orsak - q finns INTE ALLS)
def test_missing_q_returns_422(client):
    response = client.get("/search")

    assert response.status_code == 422
    error = response.json()["detail"][0]
    # Samma plats och mönster som A1 men här saknas q
    assert error["loc"] == ["query", "q"]
    assert error["type"] == "missing"


# C1: Test av gränserna (1-20. Ett steg utanför på varsin sida, alltså 0-21)
@pytest.mark.parametrize("k", [0, 21])
def test_k_out_of_bounds_returns_422(client, k):
    # Gränserna är mellan 1-20. Testar ett steg utanför på varsin sida.
    response = client.get("/search", params={"q": "silver layer", "k": k})

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["query", "k"]


# ========== DEL 2: SVAR GENOM ENDPOINT - STATUSKOD 200 ==========
#
# A2: Gränserna -INNANFÖR- och att k faktiskt NÅR ChromaDB
@pytest.mark.parametrize("k", [1, 20])
def test_k_at_bounds_returns_200_and_reaches_chroma(answering_client, fakes, k):
    response = answering_client.get("/search", params={"q": "silver layer", "k": k})

    assert response.status_code == 200
    # Endpoint ska skicka klientens k vidare. Om K fastnar på 3, 9, eller 5 syns här.
    assert fakes.collection.queries[0]["n_results"] == k


# B2: Formen på svaret. Det som Streamlit och eval-harness kommer att läsa
def test_search_returns_question_and_hits(answering_client, fakes):
    response = answering_client.get("/search", params={"q": "silver layer"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"question", "hits"}
    assert body["question"] == "silver layer"
    # En chunk i mocken ger exakt EN träff och texten ska komma från chunken
    [hit] = body["hits"]
    assert hit["text"] == fakes.chunk.content
    # Fälten skrivs ut för hand, det är kontraktet mot klienten. Byter ett fält namn ska testet gå rött DIREKT
    assert set(hit) == {
        "rank",
        "distance",
        "text",
        "document_id",
        "chunk_index",
        "filename",
        "source_type",
        "courses",
        "source_location",
    }


# ========== DEL 3: UPPSTARTEN (LIFESPAN) ==========
class FakeChromaClient:
    """
    Stand in for chromadb.HttpClient.
    Only get_collection() is used, by lifespan.

    Without a collection it raises what Chroma v1.5.9 raises when the collection is missing.
    """

    def __init__(self, collection=None):
        self.collection = collection
        self.requested = []  # Namnen som lifespan bad om

    def get_collection(self, name, *, embedding_function):
        self.requested.append(name)
        if self.collection is None:
            raise NotFoundError(f"The collection [{name}] does NOT exist")
        return self.collection


def start_with(monkeypatch, *, openai_client, chroma_client):
    """
    Patches the two client factories where lifespan USES them: in kms.api.main.
    from X import Y binds Y in main, so a patch in kms.embedding.embed is never seen.
    """
    monkeypatch.setattr("kms.api.main.get_openai_client", lambda: openai_client)
    monkeypatch.setattr("kms.api.main.get_chroma_client", lambda: chroma_client)


#
# A3: Saknas samlingen ska servern INTE starta
def test_startup_stops_when_collection_is_missing(monkeypatch):
    start_with(
        monkeypatch,
        # Korpusens LÄNGD på vektorn annars stoppar kontrollen starten av fel orsak och skriker.
        openai_client=FakeClient(vector=[0.0] * EMBEDDING_DIM),
        chroma_client=FakeChromaClient(collection=None),
    )

    # with startar appen. Kraschar lifespan når felet ner hit, och servern tar aldrig emot en fråga och skriker.
    with pytest.raises(NotFoundError):
        with TestClient(app):
            pass


#
# B3: En lyckad start med klienterna på app.state och kontrollen mot Grunden är körd
def test_startup_puts_clients_on_app_state(monkeypatch):
    openai_client = FakeClient(vector=[0.0] * EMBEDDING_DIM)
    collection = FakeCollection(ids=[], distances=[])
    chroma_client = FakeChromaClient(collection=collection)
    start_with(monkeypatch, openai_client=openai_client, chroma_client=chroma_client)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        # Det beroende som lämnas ut senare är exakt det lifespan skapade
        assert app.state.openai_client is openai_client
        assert app.state.collection is collection

    # Samlingen hämtades med korpusens namn samt att kontrollen gick mot korpusens modell
    assert chroma_client.requested == [COLLECTION_NAME]
    assert openai_client.embeddings.calls[0]["model"] == EMBEDDING_MODEL
    # ALLT efter yield ska ha körts. Rerankers klient är stängd
    assert app.state.rerank_client.is_closed


# ========== DEL 4: /ASK - FRÅGAN I BODYN, SVARET GENOM SVARSMODELLEN ==========
#
# A4:
def test_ask_returns_answer_and_sources(answering_client, fakes):
    answer_text = "Silver holds cleaned data [1]."
    # endast inne i with-blocket som testmodellen svarar.
    with answer_agent.override(model=TestModel(custom_output_text=answer_text)):
        response = answering_client.post("/ask", json={"question": "What is silver?"})

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"question", "answer", "sources"}
    assert body["question"] == "What is silver?"
    # Exakt testmodellens text, ett svar som byggs någon annanstans syns här
    assert body["answer"] == answer_text
    [source] = body["sources"]
    assert source["text"] == fakes.chunk.content
    # /ask ska lämna ut RerankedHit. En chunk ska inte ha några kopior
    assert source["copies"] == []


# B4:
@pytest.mark.parametrize("body", [{"question": ""}, {}], ids=["empty", "missing"])
def test_ask_empty_or_missing_question_returns_422(client, body):
    # json= skickar bodyn som JSON format. /ask tar ALDRIG frågan i adressen
    response = client.post("/ask", json=body)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    # Första delen säger VAR någonstans i anropet som felet sitter: body här, query i /search
    assert error["loc"] == ["body", "question"]


# C4:
@pytest.mark.parametrize("k", [0, 21])
def test_ask_k_out_of_bounds_returns_422(client, k):
    response = client.post("/ask", json={"question": "What is silver?", "k": k})

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "k"]


# D4:
# Precis innanför  ge=1, le=20 gränserna.
@pytest.mark.parametrize("k", [1, 20])
def test_ask_k_at_bounds_returns_200_and_chroma_gets_the_candidates(
    answering_client, fakes, k
):
    # /ask går vidare till svarsmodellen efter sökningen
    # Utan override stoppar spärren i conftest.py
    with answer_agent.override(model=TestModel()):
        response = answering_client.post(
            "/ask", json={"question": "What is silver layer?", "k": k}
        )

    assert response.status_code == 200
    # Chroma får alltid taket(max antal texter som är 32). K gäller sources EFTER reranking
    assert fakes.collection.queries[0]["n_results"] == RERANK_CANDIDATES


# E4:
@pytest.mark.parametrize(("k", "expected"), [(1, ["gold"]), (2, ["gold", "silver"])])
def test_ask_sources_follow_reranker_order_and_k(answering_client, fakes, k, expected):
    texts = ["bronze", "silver", "gold"]
    chunks = [make_chunk(i, text) for i, text in enumerate(texts)]
    # Tre chunks i Chromas ordning.
    # Dependencies läser fakes först när anropet görs
    fakes.session = FakeSession(chunks)
    fakes.collection = FakeCollection(
        ids=[str(chunk.vector_id) for chunk in chunks], distances=[0.1, 0.2, 0.3]
    )

    with answer_agent.override(model=TestModel()):
        response = answering_client.post(
            "/ask", json={"question": "Which layers?", "k": k}
        )

    assert response.status_code == 200
    sources = response.json()["sources"]
    # Omrankarens ordning är Chromas baklänges, och k klipper listan
    assert [source["text"] for source in sources] == expected
    assert [source["rank"] for source in sources] == list(range(1, k + 1))


# ========== DEL 5: API-KEY + STATUSKOD 401 ==========
#
# A5:
# Ett anrop per endpoint som kräver nyckeln, samma form som klienten skickar det
LOCKED_REQUESTS = {
    "search": ("GET", "/search", {"params": {"q": "silver layer"}}),
    "ask": ("POST", "/ask", {"json": {"question": "What is silver?"}}),
    "quiz": ("POST", "/quiz", {"json": {"course": "python", "topic": "Bella"}}),
    "exam_question": ("POST", "/exam/question", {"json": {"course": "python"}}),
    "exam_grade": (
        "POST",
        "/exam/grade",
        {
            "json": {
                "question": "Who is Bella?",
                "answer": "The boss",
                "document_id": 1,
                "chunk_index": 0,
            }
        },
    ),
    "courses": ("GET", "/courses", {}),
}


@pytest.mark.parametrize("endpoint", list(LOCKED_REQUESTS))
# bytes: klienten vägrar en str utanför ASCII tecken
@pytest.mark.parametrize(
    "key", [None, "wrong-key", b"\xe5\xe4\xf6"], ids=["missing", "wrong", "non_ascii"]
)
def test_missing_or_wrong_key_returns_401_and_never_reaches_chroma(
    answering_client, fakes, endpoint, key
):
    # answering_client skickar rätt nyckel.
    # Saknad: den tas bort ur klienten.
    # Fel: en annan nyckel i anropet, som ersätter klientens.
    if key is None:
        del answering_client.headers["X-API-Key"]
        headers = {}
    else:
        headers = {"X-API-Key": key}

    method, path, kwargs = LOCKED_REQUESTS[endpoint]
    response = answering_client.request(method, path, headers=headers, **kwargs)

    assert response.status_code == 401
    # HTTP kräver att ett 401-svar säger hur man autentiserar sig
    assert response.headers["www-authenticate"] == "APIKey"
    # Lås är FÖRE endpointen, frågan når aldrig ens Chroma
    assert fakes.collection.queries == []


# B5:
def test_health_needs_no_key():
    response = TestClient(app).get("/health")

    assert response.status_code == 200


# C5: Azure anropar /health var 10:e sekund. Logfire ska visa de riktiga anropen
def test_health_leaves_no_trace_in_logfire(capfire):
    client = TestClient(app)

    client.get("/courses")
    client.get("/health")

    spans = capfire.exporter.exported_spans_as_dict()
    assert {span["attributes"]["http.route"] for span in spans} == {"/courses"}


# ========== DEL 6: KURSERNA ==========
#
# A6:
def test_courses_returns_the_course_tags(answering_client, fakes):
    response = answering_client.get("/courses")

    assert response.status_code == 200
    assert response.json() == {"courses": fakes.course_tags}


# B6:
# Samma unknown kurs i båda formerna som klienten skickar
UNKNOWN_COURSE_REQUESTS = {
    "search": (
        "GET",
        "/search",
        {"params": {"q": "silver layer", "courses": ["python", "no_such_course"]}},
    ),
    "ask": (
        "POST",
        "/ask",
        {
            "json": {
                "question": "What is silver?",
                "courses": ["python", "no_such_course"],
            }
        },
    ),
    "quiz": ("POST", "/quiz", {"json": {"course": "no_such_course", "topic": "Bella"}}),
    "exam_question": ("POST", "/exam/question", {"json": {"course": "no_such_course"}}),
}


@pytest.mark.parametrize("endpoint", list(UNKNOWN_COURSE_REQUESTS))
def test_unknown_course_returns_422_and_never_reaches_chroma(
    answering_client, fakes, endpoint
):
    method, path, kwargs = UNKNOWN_COURSE_REQUESTS[endpoint]
    response = answering_client.request(method, path, **kwargs)

    assert response.status_code == 422
    # Felet ska namnge den okända kursen och BARA den
    assert response.json()["detail"] == "Unknown courses: no_such_course"
    assert fakes.collection.queries == []


# C6:
# Två värden, inget av standardvärdet ska ge None
@pytest.mark.parametrize(
    ("courses", "expected_where"),
    [
        (["ai_ops"], {"courses": {"$contains": "ai_ops"}}),
        (
            ["python", "sql_analytics"],
            {
                "$or": [
                    {"courses": {"$contains": "python"}},
                    {"courses": {"$contains": "sql_analytics"}},
                ]
            },
        ),
    ],
)
def test_search_and_ask_send_known_courses_to_chroma(
    answering_client, fakes, courses, expected_where
):
    # /search, listan i adressen, en courses= per kurs
    answering_client.get("/search", params={"q": "silver layer", "courses": courses})
    # /ask, listan i bodyn
    with answer_agent.override(model=TestModel()):
        answering_client.post(
            "/ask", json={"question": "What is silver?", "courses": courses}
        )

    # En fråga per endpoint mot Chroma, båda med filtret
    assert [query["where"] for query in fakes.collection.queries] == [
        expected_where,
        expected_where,
    ]


# ========== DEL 7: /QUIZ - FRÅGOR MED FACIT OCH KÄLLOR ==========
#
# A7:
def test_quiz_with_topic_gives_each_question_its_source(answering_client, fakes):
    texts = ["Bella eats.", "Bella sleeps.", "Bella jumps."]
    chunks = [make_chunk(i, text) for i, text in enumerate(texts)]
    fakes.session = FakeSession(chunks)
    fakes.collection = FakeCollection(
        ids=[str(chunk.vector_id) for chunk in chunks], distances=[0.1, 0.2, 0.3]
    )
    answer = [make_question(source=1), make_question(source=3)]

    with quiz_agent.override(model=quiz_model(answer)):
        response = answering_client.post(
            "/quiz", json={"course": "python", "topic": "Bella"}
        )

    assert response.status_code == 200
    questions = response.json()["questions"]
    # Omrankarens ordning är Chromas baklänges: källa 1 är den sista texten
    assert [q["source"]["text"] for q in questions] == ["Bella jumps.", "Bella eats."]
    # Ordningen är slumpad, därför jämförs alternativen sorterade
    assert sorted(questions[0]["options"]) == [
        "A cat",
        "A dog",
        "A rabbit",
        "A rooster",
    ]
    assert questions[0]["correct_answer"] == "A rabbit"
    # Sökningen är begränsad till kursen
    assert fakes.collection.queries[0]["where"] == {"courses": {"$contains": "python"}}


# B7:
def test_quiz_without_topic_uses_random_chunks(answering_client, fakes):
    with quiz_agent.override(model=quiz_model([make_question()])):
        response = answering_client.post("/quiz", json={"course": "python"})

    assert response.status_code == 200
    source = response.json()["questions"][0]["source"]
    assert source["text"] == fakes.chunk.content
    # En slumpad chunk har inget avstånd, och Chroma har aldrig fått någon fråga
    assert source["distance"] is None
    assert fakes.collection.queries == []


# C7:
@pytest.mark.parametrize(
    ("field", "value"),
    [("topic", ""), ("count", 0), ("count", 11), ("language", "Finnish")],
)
def test_quiz_invalid_field_returns_422(client, field, value):
    response = client.post("/quiz", json={"course": "python", field: value})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


# ========== DEL 8: /EXAM - EN ÖPPEN FRÅGA OCH RÄTTNINGEN AV SVARET ==========
#
# A8:
def test_exam_question_comes_with_its_source(answering_client, fakes):
    texts = ["Bella eats.", "Bella sleeps.", "Bella plots."]
    chunks = [make_chunk(i, text) for i, text in enumerate(texts)]
    fakes.session = FakeSession(chunks)
    fakes.collection = FakeCollection(
        ids=[str(chunk.vector_id) for chunk in chunks], distances=[0.1, 0.2, 0.3]
    )
    answer = {"questions": [{"question": "Why does Bella plot?", "source": 1}]}

    with question_agent.override(model=exam_model(answer)):
        response = answering_client.post(
            "/exam/question", json={"course": "python", "topic": "Bella"}
        )

    assert response.status_code == 200
    body = response.json()
    assert body["question"] == "Why does Bella plot?"
    # Omrankarens ordning är Chromas baklänges: källa 1 är den sista texten
    assert body["source"]["text"] == "Bella plots."
    # De två numren som sidan skickar tillbaka med svaret
    assert (body["source"]["document_id"], body["source"]["chunk_index"]) == (1, 2)
    assert fakes.collection.queries[0]["where"] == {"courses": {"$contains": "python"}}


# B8:
def test_no_exam_question_gives_none(answering_client):
    with question_agent.override(model=exam_model({"questions": []})):
        response = answering_client.post("/exam/question", json={"course": "python"})

    assert response.status_code == 200
    assert response.json() == {"question": None, "source": None}


# C8:
@pytest.mark.parametrize(
    ("answer", "language", "verdict"),
    [("The boss", "English", "correct"), ("Vet inte", "Swedish", "incorrect")],
)
def test_exam_grade_reads_the_source_and_returns_the_verdict(
    answering_client, fakes, answer, language, verdict
):
    prompts = []
    grade = {"feedback": "Bella is the boss.", "verdict": verdict}

    with grade_agent.override(model=exam_model(grade, prompts=prompts)):
        response = answering_client.post(
            "/exam/grade",
            json={
                "question": "Who is Bella?",
                "answer": answer,
                "document_id": 1,
                "chunk_index": 0,
                "language": language,
            },
        )

    assert response.status_code == 200
    assert response.json() == grade
    assert fakes.chunk.content in prompts[0]
    assert "Question: Who is Bella?" in prompts[0]
    assert f"Student's answer: {answer}" in prompts[0]
    assert prompts[0].endswith(f"Write the feedback in {language}.")


# D8:
def test_exam_grade_without_its_source_returns_404(answering_client, fakes):
    fakes.session = FakeSession([])

    response = answering_client.post(
        "/exam/grade",
        json={
            "question": "Who is Bella?",
            "answer": "The boss",
            "document_id": 1,
            "chunk_index": 99,
        },
    )

    assert response.status_code == 404


# E8:
@pytest.mark.parametrize("answer", ["", "B" * 2001], ids=["empty", "too_long"])
def test_exam_grade_invalid_answer_returns_422(client, answer):
    response = client.post(
        "/exam/grade",
        json={
            "question": "Who is Bella?",
            "answer": answer,
            "document_id": 1,
            "chunk_index": 0,
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "answer"]


# F8:
@pytest.mark.parametrize(("verdict", "expected"), [("correct", 200), ("perfect", 422)])
def test_exam_question_takes_the_history(answering_client, verdict, expected):
    prompts = []
    turn = {
        "question": "Who is Bella?",
        "answer": "The boss",
        "verdict": verdict,
        "feedback": "Bella is the boss.",
    }

    with question_agent.override(model=exam_model({"questions": []}, prompts=prompts)):
        response = answering_client.post(
            "/exam/question", json={"course": "python", "history": [turn]}
        )

    assert response.status_code == expected
    # Ett nekat anrop når aldrig modellen
    assert len(prompts) == (expected == 200)
    if prompts:
        assert "Student's answer: The boss\nVerdict: correct" in prompts[0]


# G8:
@pytest.mark.parametrize("path", ["/quiz", "/exam/question"])
def test_no_course_searches_every_course(answering_client, fakes, path):
    with (
        quiz_agent.override(model=quiz_model([], [])),
        question_agent.override(model=exam_model({"questions": []}, {"questions": []})),
    ):
        with_topic = answering_client.post(path, json={"topic": "Bella"})
        without_topic = answering_client.post(path, json={})

    assert (with_topic.status_code, without_topic.status_code) == (200, 200)
    # Bara anropet med ämne söker i Chroma, och då utan kursfilter
    assert [query["where"] for query in fakes.collection.queries] == [None]
