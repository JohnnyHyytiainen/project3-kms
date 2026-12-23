# main.py - KMS servering, själva FastAPI appen
# Kod: Engelska
# Kommentarer: Svenska

"""
Serving layer for the KMS. The FastAPI app lives here and no where else.
GET /health: endpoint to prove that the process starts - Liveness only.
GET /courses: endpoint for the course list - Every course tag in Postgres, sorted. Requires X-API-Key
GET /search: endpoint for searches - Question in and sources out. NO reranking, NO generation. Requires X-API-Key
POST /ask: endpoint for answers - Question in, the answer + its sources out. Reranked by Grunden. Requires X-API-Key
POST /quiz: endpoint for a quiz - Maybe a course and a topic in, questions with answers + their sources out. Requires X-API-Key
POST /exam/question: endpoint for an exam - Maybe a course and a topic in, ONE open question + its source out. Requires X-API-Key
POST /exam/grade: endpoint for the grading - The question, its source and the written answer in, feedback + verdict out. Requires X-API-Key
"""

from collections.abc import Iterator
from contextlib import asynccontextmanager
import random
import secrets
from typing import Annotated, Literal

from chromadb.api.models.Collection import Collection
import logfire
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import APIKeyHeader
from openai import OpenAI
import httpx2
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from kms.config import settings
from kms.db.models import Course
from kms.embedding.constants import COLLECTION_NAME
from kms.embedding.embed import (
    get_chroma_client,
    get_openai_client,
    require_embedding_ready,
)
from kms.generation.agent import generate_answer
from kms.generation.exam import (
    ExamGrade,
    generate_exam_grade,
    generate_exam_question,
)
from kms.generation.exam_instructions import ExamTurn
from kms.generation.quiz import generate_quiz
from kms.retrieval.random_chunks import random_hits
from kms.retrieval.rerank import (
    RERANK_CANDIDATES,
    RerankedHit,
    get_rerank_client,
    rerank,
)
from kms.retrieval.search import SearchHit, search
from kms.retrieval.source_chunk import get_source


# ===== CONSTANTS =====
# Källor till quizagent, fler än ställda frågor om source utan innehåll väljs
# Random chunks är inte valda efter content därför 2x TOPIC_SOURCES
# Språk är begränsat till Svenska + Engelska först
TOPIC_SOURCES = 10
RANDOM_SOURCES = 20
Language = Literal["Swedish", "English"]


# ===== 1: Klienterna skapas EN GÅNG när servern startar =====
# async är ett krav ifrån FastAPI här. Det som blockerar görs INNAN servern tar emot trafik och allt är tomt.
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Varje client har sin egen pool. Skapas de per anrop kastas poolen varje gång
    app.state.engine = create_engine(settings.database_url)
    logfire.instrument_sqlalchemy(engine=app.state.engine)
    app.state.openai_client = get_openai_client()
    # RERANKERS klient med sin egen pool, en för hela processen
    app.state.rerank_client = get_rerank_client()
    # get_collection och INTE get_or_create_collection.
    # Sökningen får ALDRIG skapa ett tomt index.
    # Saknas samlingen ska servern INTE starta alls.
    app.state.collection = get_chroma_client().get_collection(
        COLLECTION_NAME, embedding_function=None
    )
    # Rätt nyckel, rätt modell, rätt dimension, innan första frågan
    require_embedding_ready(app.state.openai_client)
    yield
    # Allt efter yield körs när servern stängs
    app.state.engine.dispose()
    app.state.rerank_client.close()


# ===== 2: Logfire: Slås på här och INGEN annanstans =====
logfire.configure(
    token=settings.LOGFIRE_TOKEN,
    send_to_logfire="if-token-present",
    service_name="kms-api",
)

# Appen ska startas EN GÅNG på modulnivå. Uvicorn letar upp den via 'kms.api.main:app'
app = FastAPI(
    title="KMS platform",
    description="Search and answers over the course material. Every answer comes with its sources.",
    lifespan=lifespan,
)

# Kräver appen därför sätts logfire EFTER den skapats. En rad per anrop till API't
# förutom just /health endpointen som Azure 'probar' var 10sek
# Azures egen probe räknas inte som trafik
logfire.instrument_fastapi(app, excluded_urls="/health$")
# Varje körning av svarsagent med modellanrop + tokens
logfire.instrument_pydantic_ai()
# Varje request ut över HTTP: Embedding hos grunden, Chroma OCH modellanrop.
# Gäller också klienter skapade före den här raden
logfire.instrument_httpx()


# ===== 3: Beroenden, lämnas ut per anrop med Depends =====
# lifespan skapar klienterna en gång. Funktionerna under lämnar bara ut dom.
def get_session(request: Request) -> Iterator[Session]:
    """One session PER request, borrowed from SQLAlchemy engine pool and returned afterwards."""
    # yield - FastAPI kör raderna efter yield när anropet är klart - även när något går fel
    with Session(request.app.state.engine) as session:
        yield session


def get_embedding_client(request: Request) -> OpenAI:
    """
    The client that embeds the question.
    Same model as the corpus.
    """
    return request.app.state.openai_client


def get_chroma_collection(request: Request) -> Collection:
    """
    The collection the search reads from.
    Created once in lifespan.
    """
    return request.app.state.collection


def get_reranker_client(request: Request) -> httpx2.Client:
    """
    The client that calls Grundens Reranker model.
    Created once in lifespan.
    """
    return request.app.state.rerank_client


# Typ + depends i ett och samma namn. Samma tre ska återanvändas av /ask-endpoint senare.
SessionDep = Annotated[Session, Depends(get_session)]
EmbeddingClientDep = Annotated[OpenAI, Depends(get_embedding_client)]
CollectionDep = Annotated[Collection, Depends(get_chroma_collection)]
RerankerClientDep = Annotated[httpx2.Client, Depends(get_reranker_client)]
# APIKeyHeader läser headern X-API-Key. Saknas den eller är tom får jag 401.
api_key_header = APIKeyHeader(name="X-API-Key")


def get_course_tags(session: SessionDep) -> list[str]:
    """
    Every course tag in Postgres, sorted.
    All the courses a search can be limited to.
    """
    return list(
        session.execute(select(Course.course_tag).order_by(Course.course_tag)).scalars()
    )


CourseTagsDep = Annotated[list[str], Depends(get_course_tags)]


def require_known_courses(courses: list[str] | None, known: list[str]) -> None:
    """
    Stops the request with code 422 when a chosen course isnt in Postgres.
    Returns nothing.
    """
    # Mängd skillnad, de valda kurserna som saknas bland de kända sorteras för ett stabilt felmeddelande
    unknown = sorted(set(courses or []) - set(known))
    if unknown:
        raise HTTPException(
            status_code=422, detail=f"Unknown courses: {', '.join(unknown)}"
        )


def require_api_key(api_key: Annotated[str, Depends(api_key_header)]) -> None:
    """
    Stops the request with 401 unless X-API-Key matches KMS_API_KEY. Returns nothing.
    """
    # compare_digest tar lika lång tid oavsett var skillnaden sitter.
    # encode(): compare_digest vägrar str med tecken utanför ASCII, bytes tar allt.
    if not secrets.compare_digest(api_key.encode(), settings.KMS_API_KEY.encode()):
        # Samma svar som en saknad nyckel
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "APIKey"},
        )


# ===== 4: Formen på det som kommer IN och kommer ut =====
class SearchResponse(BaseModel):
    question: str
    hits: list[SearchHit]


class CoursesResponse(BaseModel):
    courses: list[str]


# Body till /ask-endpointen. Samma gränser som q och k i /search
class AskRequest(BaseModel):
    question: str = Field(min_length=1, description="The question")
    k: int = Field(default=5, ge=1, le=20, description="The number of sources")
    courses: list[str] | None = Field(
        default=None,
        description="Limit the search to these courses. None searches EVERY course",
    )


class AskResponse(BaseModel):
    question: str
    answer: str
    sources: list[RerankedHit]


# Body till /quiz-endpointen. Ett quiz gäller EN kurs eller alla
class QuizRequest(BaseModel):
    course: str | None = Field(
        default=None,
        description="The course the questions come from. None draws from EVERY course",
    )
    topic: str | None = Field(
        default=None,
        min_length=1,
        description="What the questions are about. None draws random parts of the course",
    )
    count: int = Field(default=5, ge=1, le=10, description="The number of questions")
    language: Language = "Swedish"


# EN fråga på väg ut - alternativen är random och källan ligger i frågan
class QuizItem(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    # Med ämne kommer källan från reranker, utan ämne är det en random chunk
    source: RerankedHit | SearchHit


class QuizResponse(BaseModel):
    course: str | None
    topic: str | None
    questions: list[QuizItem]


# Body till /exam/question-endpointen. Ett förhör gäller EN kurs eller alla
class ExamQuestionRequest(BaseModel):
    course: str | None = Field(
        default=None,
        description="The course the question comes from. None draws from EVERY course",
    )
    topic: str | None = Field(
        default=None,
        min_length=1,
        description="What the question is about. None draws random parts of the course",
    )
    language: Language = "Swedish"
    # Taket håller nere prompten i ett långt förhör
    history: list[ExamTurn] = Field(
        default=[],
        max_length=30,
        description="The earlier turns of the exam, the oldest first",
    )


class ExamQuestionResponse(BaseModel):
    # Båda är None när kursen inte täcker ämnet
    question: str | None
    source: RerankedHit | SearchHit | None


# Body till /exam/grade-endpointen. Källan pekas ut med de två numren ur /exam/question
class ExamGradeRequest(BaseModel):
    question: str = Field(min_length=1, description="The question from /exam/question")
    answer: str = Field(
        min_length=1, max_length=2000, description="The answer the student wrote"
    )
    document_id: int = Field(description="document_id of the question's source")
    chunk_index: int = Field(description="chunk_index of the question's source")
    language: Language = "Swedish"


# ===== HEALTH ENDPOINT =====
@app.get("/health")
def health_endpoint() -> dict[str, str]:
    """
    Endpoint for liveness only. Prove that process is up and answers.
    Says NOTHING regarding Postgres, Chroma or Grunden.ai.
    """
    return {"status": "ok"}


# ===== COURSES ENDPOINT =====
@app.get("/courses", dependencies=[Depends(require_api_key)])
def courses_endpoint(course_tags: CourseTagsDep) -> CoursesResponse:
    """
    Lists every course tag existing in Postgres and sorts them. The page fills its course picker from here.
    """
    return CoursesResponse(courses=course_tags)


# ===== SEARCH ENDPOINT =====
@app.get("/search", dependencies=[Depends(require_api_key)])
def search_endpoint(
    q: Annotated[str, Query(min_length=1, description="The question")],
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    known_courses: CourseTagsDep,
    # k och courses är sist: en parameter med standardvärde måste stå efter dem utan
    k: Annotated[int, Query(ge=1, le=20, description="Number of sources")] = 5,
    # En lista i adressen kräver Query: ?courses=python&courses=sql_analytics
    courses: Annotated[
        list[str] | None,
        Query(
            description="Limit the search to these courses. None searches every course"
        ),
    ] = None,
) -> SearchResponse:
    """
    Embeds the question using bge-m3, fetches the K nearest chunks from ChromaDB and their text,
    document, course and source_location from Postgres.
    """
    require_known_courses(courses, known_courses)
    hits = search(
        q,
        k,
        session=session,
        openai_client=openai_client,
        collection=collection,
        courses=courses,
    )
    return SearchResponse(question=q, hits=hits)


# ===== ASK ENDPOINT =====
# Param heter body och inte request då request redan betyder något annat.
@app.post("/ask", dependencies=[Depends(require_api_key)])
def ask_endpoint(
    body: AskRequest,
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    rerank_client: RerankerClientDep,
    known_courses: CourseTagsDep,
) -> AskResponse:
    """
    Fetches the RERANK_CANDIDATES chunks the same way as /search does,
    collapses duplicate texts and lets the reranker choose the @K hits that reach the answer model.
    The sources are those @K hits.
    """
    require_known_courses(body.courses, known_courses)
    # Max taket ur Chroma, hur många requests(kandidater) Grunden tillåter per anrop(32)
    candidates = search(
        body.question,
        RERANK_CANDIDATES,
        session=session,
        openai_client=openai_client,
        collection=collection,
        courses=body.courses,
    )
    # Reranker(omrankaren) ska bestämma ordningen, de top K första ska nå modellen
    hits = rerank(body.question, candidates, client=rerank_client)[: body.k]

    # Frågan och träffarna(hits) till svarsmodellen
    answer = generate_answer(body.question, hits)
    return AskResponse(question=body.question, answer=answer, sources=hits)


# ===== KÄLLORNA TILL QUIZ OCH FÖRHÖR =====
def find_course_sources(
    course: str | None,
    topic: str | None,
    *,
    session: Session,
    openai_client: OpenAI,
    collection: Collection,
    rerank_client: httpx2.Client,
) -> list[SearchHit]:
    """
    The sources for questions from ONE course, or from EVERY course when it is None.

    WITH a topic, the sources are found the same way as in /ask,
    WITHOUT a topic they are randomized chunks.
    """
    if not topic:
        return random_hits(course, RANDOM_SOURCES, session=session)
    # Samma väg in som /ask, ämnet tar frågans plats
    candidates = search(
        topic,
        RERANK_CANDIDATES,
        session=session,
        openai_client=openai_client,
        collection=collection,
        courses=None if course is None else [course],
    )
    return rerank(topic, candidates, client=rerank_client)[:TOPIC_SOURCES]


# ===== QUIZ ENDPOINT =====
@app.post("/quiz", dependencies=[Depends(require_api_key)])
def quiz_endpoint(
    body: QuizRequest,
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    rerank_client: RerankerClientDep,
    known_courses: CourseTagsDep,
) -> QuizResponse:
    """
    Writes a multi-choice quiz from ONE course, or from EVERY course.

    WITH a topic, the sources are found the the same way as in /ask,
    WITHOUT a topic they are randomized chunks.

    The list of questions can be SHORTER than the count and empty
    when the course does not cover the topic.
    """
    if body.course is not None:
        require_known_courses([body.course], known_courses)
    hits = find_course_sources(
        body.course,
        body.topic,
        session=session,
        openai_client=openai_client,
        collection=collection,
        rerank_client=rerank_client,
    )

    questions = generate_quiz(
        hits, count=body.count, language=body.language, topic=body.topic
    )
    return QuizResponse(
        course=body.course,
        topic=body.topic,
        questions=[
            QuizItem(
                question=q.question,
                # ett sample med k=4 ger alla fyra i en ny och random ordning sen
                options=random.sample([q.correct_answer, *q.wrong_answers], k=4),
                correct_answer=q.correct_answer,
                explanation=q.explanation,
                source=hits[q.source - 1],
            )
            for q in questions
        ],
    )


# ===== EXAM ENDPOINTS =====
@app.post("/exam/question", dependencies=[Depends(require_api_key)])
def exam_question_endpoint(
    body: ExamQuestionRequest,
    session: SessionDep,
    openai_client: EmbeddingClientDep,
    collection: CollectionDep,
    rerank_client: RerankerClientDep,
    known_courses: CourseTagsDep,
) -> ExamQuestionResponse:
    """
    Writes ONE open question from ONE course or from EVERY course,
    using the source it is built on.
    The sources are found the same way as in /quiz.
    """
    if body.course is not None:
        require_known_courses([body.course], known_courses)
    hits = find_course_sources(
        body.course,
        body.topic,
        session=session,
        openai_client=openai_client,
        collection=collection,
        rerank_client=rerank_client,
    )
    question = generate_exam_question(
        hits, language=body.language, topic=body.topic, history=body.history
    )
    if question is None:
        return ExamQuestionResponse(question=None, source=None)
    return ExamQuestionResponse(
        question=question.question, source=hits[question.source - 1]
    )


@app.post("/exam/grade", dependencies=[Depends(require_api_key)])
def exam_grade_endpoint(body: ExamGradeRequest, session: SessionDep) -> ExamGrade:
    """
    Grades the students answer against the source of the question.
    The text of the source is read from Postgres.
    """
    hit = get_source(body.document_id, body.chunk_index, session=session)
    # Indexet kan ha byggts om mellan frågan och svaret
    if hit is None:
        raise HTTPException(status_code=404, detail="The source does not exist")
    return generate_exam_grade(
        hit, question=body.question, answer=body.answer, language=body.language
    )
