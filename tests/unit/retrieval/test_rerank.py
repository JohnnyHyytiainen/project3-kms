# test_rerank.py
# Tester för omrankningen i kms.retrieval.rerank scriptet
# =========
# rerank() får sin klient som argument.
# Testerna ger den en httpx2.Client med MockTransport så att varje anrop går
# till en funktion i testet och aldrig ut på nätet.
#
# Träffarna är SearchHit och har samma form som search() lämnar ut.
#
# Del 1: Collapsing
# A1: Samma text i två dokument ska bli EN träff, det andra dokumentet ska följa med som en kopia.
# B1: Samma dokument två gånger blir ingen kopia utan endast en träff.
#
# Del 2: Omrankningen
# A2: Grunden får frågan och de unika texterna, ordningen ska följa poängen med nya ranken
# B2: Inga träffar ger inget anrop
#
# Del 3: Felvägen(Failure path)
# A3: 429 ger nya försök och svaret efter
# B3: 429 i alla försök och 500 kastar HTTPStatusError

import json

import httpx2
import pytest

from kms.embedding.constants import MAX_RETRIES
from kms.retrieval.rerank import collapse_duplicate_texts, rerank
from kms.retrieval.search import SearchHit


# === Helper functions - Träffar och client ===
def create_hit(rank, text, *, document_id, courses=("data_platform",)):
    return SearchHit(
        rank=rank,
        distance=0.1 * rank,
        text=text,
        document_id=document_id,
        chunk_index=0,
        filename=f"doc_{document_id}.md",
        source_type="markdown",
        courses=list(courses),
        source_location=None,
    )


def client_for(handler):
    # Adress ska aldrig nå ut, MockTransport står för svaren
    return httpx2.Client(
        base_url="http://rerank.test", transport=httpx2.MockTransport(handler)
    )


# ===== DEL 1: COLLAPSING ======
#
# A1:
def test_same_text_in_two_docs_become_one_hit_with_copy():
    hits = [
        create_hit(1, "silver", document_id=1, courses=["data_platform"]),
        create_hit(2, "gold", document_id=2),
        create_hit(3, "silver", document_id=3, courses=["data_warehouse"]),
    ]

    collapsed = collapse_duplicate_texts(hits)

    # Chromas ordning med en träff per text
    assert [hit.text for hit in collapsed] == ["silver", "gold"]
    # Första träffen(hit) ska behållas, andra dokumentet ska stå kvar med filnamn+kurs
    silver = collapsed[0]
    assert silver.document_id == 1
    assert [(c.document_id, c.filename, c.courses) for c in silver.copies] == [
        (3, "doc_3.md", ["data_warehouse"])
    ]
    assert collapsed[1].copies == []


# B1:
def test_same_document_twice_gives_no_copy():
    hits = [
        create_hit(1, "silver", document_id=9),
        create_hit(2, "silver", document_id=9),
    ]

    [hit] = collapse_duplicate_texts(hits)

    assert hit.copies == []


# ====== DEL 2: OMRANKNINGEN =====
#
# A2:
def test_rerank_sends_unique_texts_and_orders_by_score():
    sent = []
    scores = {"bronze": 0.2, "silver": 0.9, "gold": 0.5}

    def handler(request):
        sent.append(json.loads(request.content))
        texts = sent[-1]["texts"]
        return httpx2.Response(
            200, json=[{"index": i, "score": scores[t]} for i, t in enumerate(texts)]
        )

    hits = [
        create_hit(1, "bronze", document_id=1),
        create_hit(2, "silver", document_id=2),
        create_hit(3, "bronze", document_id=3),
        create_hit(4, "gold", document_id=4),
    ]

    reranked = rerank("Which layer?", hits, client=client_for(handler))

    # ett anrop med frågan och varje text en gång
    assert sent == [{"query": "Which layer?", "texts": ["bronze", "silver", "gold"]}]
    # Högsta poängen hamnar först och rank 1 till 3 i nya ordningen
    assert [hit.text for hit in reranked] == ["silver", "gold", "bronze"]
    assert [hit.rank for hit in reranked] == [1, 2, 3]


# B2:
def test_rerank_without_hits_makes_no_call():
    sent = []

    def handler(request):
        sent.append(request)
        return httpx2.Response(200, json=[])

    assert rerank("Which layer?", [], client=client_for(handler)) == []
    assert sent == []


# ====== DEL 3: FAILURE PATH(FELVÄGEN) ======
#
# A3:
def test_rerank_retries_on_429_and_uses_answer_after():
    calls = []

    def handler(request):
        calls.append(request)
        # Två 429 felkoder först. Retry-after 0 så att testet inte väntar
        if len(calls) < 3:
            return httpx2.Response(429, headers={"Retry-After": "0"})
        return httpx2.Response(200, json=[{"index": 0, "score": 0.4}])

    [hit] = rerank(
        "Which layer?",
        [create_hit(1, "silver", document_id=1)],
        client=client_for(handler),
    )

    assert len(calls) == 3
    assert hit.text == "silver"


# B3:
@pytest.mark.parametrize(
    ("status", "expected_calls"),
    [(429, MAX_RETRIES), (500, 1)],
    ids=["429_every_attempt", "500"],
)
def test_rerank_raises_on_error_from_grunden(status, expected_calls):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx2.Response(status, headers={"Retry-After": "0"})

    with pytest.raises(httpx2.HTTPStatusError) as error:
        rerank(
            "Which layer?",
            [create_hit(1, "silver", document_id=1)],
            client=client_for(handler),
        )

    assert error.value.response.status_code == status
    # vid statudkod 429: försök MAX_RETRIES antal gånger.
    # vid statuskod 500: en gång.
    assert len(calls) == expected_calls
