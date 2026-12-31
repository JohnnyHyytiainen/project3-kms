# course_sources.py
# Alla källorna till quiz och förhöret
# Kod: Engelska
# Kommentarer: Svenska

import httpx2
from chromadb.api.models.Collection import Collection
from openai import OpenAI
from sqlalchemy.orm import Session

from kms.retrieval.random_chunks import random_hits
from kms.retrieval.rerank import RERANK_CANDIDATES, rerank
from kms.retrieval.search import SearchHit, search

# Sources(källor) till quiz agenten fler än ställda frågor om source utan innehåll väljs
# Random chunks är inte valda efter content därför 2x TOPIC_SOURCES
TOPIC_SOURCES = 10
RANDOM_SOURCES = 20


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
    # Samma väg in som /ask endpoint, ämnet tar frågans plats
    candidates = search(
        topic,
        RERANK_CANDIDATES,
        session=session,
        openai_client=openai_client,
        collection=collection,
        courses=None if course is None else [course],
    )
    return rerank(topic, candidates, client=rerank_client)[:TOPIC_SOURCES]
