# main.py - KMS servering, själva FastAPI appen
# Kod: Engelska
# Kommentarer: Svenska

"""
Serving layer for the KMS. The FastAPI app lives here and no where else.
GET /health: endpoint to prove that the process starts - Liveness only.
GET /courses: endpoint for the course list - Every course tag in Postgres, sorted. Requires X-API-Key
GET /search: endpoint for searches - Question in and sources out. NO reranking, NO generation. Requires X-API-Key
POST /ask: endpoint for answers - Question in, the answer + its sources out. Reranked by Grunden. Requires X-API-Key
"""

from collections.abc import Iterator
from contextlib import asynccontextmanager
import secrets
from typing import Annotated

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
from kms.retrieval.rerank import (
    RERANK_CANDIDATES,
    RerankedHit,
    get_rerank_client,
    rerank,
)
from kms.retrieval.search import SearchHit, search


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
logfire.instrument_fastapi(app)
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


# HEALTH ENDPOINT
@app.get("/health")
def health_endpoint() -> dict[str, str]:
    """
    Endpoint for liveness only. Prove that process is up and answers.
    Says NOTHING regarding Postgres, Chroma or Grunden.ai.
    """
    return {"status": "ok"}


# COURSES ENDPOINT
@app.get("/courses", dependencies=[Depends(require_api_key)])
def courses_endpoint(course_tags: CourseTagsDep) -> CoursesResponse:
    """
    Lists every course tag existing in Postgres and sorts them. The page fills its course picker from here.
    """
    return CoursesResponse(courses=course_tags)


# SEARCH ENDPOINT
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


# ASK ENDPOINT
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
