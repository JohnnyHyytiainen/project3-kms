# dependencies.py - Script för det som lämnas ut till mina endpoints med Depends
# samt kontrollerna före dom
#
# Kod: Engelska
# Kommentarer: Svenska

import secrets
from collections.abc import Iterator
from typing import Annotated

import httpx2
from chromadb.api.models.Collection import Collection
from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from openai import OpenAI
from sqlalchemy import select
from sqlalchemy.orm import Session

from kms.config import settings
from kms.db.models import Course


# ==== CLIENTS =====
# lifespan skapar klienterna en gång. Funktionerna under lämnar bara ut dom.
def get_session(request: Request) -> Iterator[Session]:
    """
    One session PER request, borrowed from SQLAlchemy engine pool and returned afterwards.
    """
    # yield - FastAPI kör raderna efter yield när anropet är klart - även när något går fel
    with Session(request.app.state.engine) as session:
        yield session


# Hämtar embedding client
def get_embedding_client(request: Request) -> OpenAI:
    """
    The client that embeds the question.
    Same model as the corpus.
    """
    return request.app.state.openai_client


# Hämtar samlingen som search/ läser från
def get_chroma_collection(request: Request) -> Collection:
    """
    The collection the search reads from.
    Created once in lifespan.
    """
    return request.app.state.collection


# Hämtar klienten som kallar på reranker modellen
def get_reranker_client(request: Request) -> httpx2.Client:
    """
    The client that calls Grundens Reranker model.
    Created once in lifespan.
    """
    return request.app.state.rerank_client


# Typ + depends i ett och samma namn.
# Varje router ber om exakt det den behöver
SessionDep = Annotated[Session, Depends(get_session)]
EmbeddingClientDep = Annotated[OpenAI, Depends(get_embedding_client)]
CollectionDep = Annotated[Collection, Depends(get_chroma_collection)]
RerankerClientDep = Annotated[httpx2.Client, Depends(get_reranker_client)]
# ===== API-NYCKELN =====
# APIKeyHeader läser headern X-API-Key. Saknas den eller är tom får jag 401.
api_key_header = APIKeyHeader(name="X-API-Key")


# ===== KURSERNA =====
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
