# search.py
# GET /search, frågan går in och källorna ut
# Kod: Engelska
# Kommentarer: Svenska

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from kms.api.dependencies import (
    CollectionDep,
    CourseTagsDep,
    EmbeddingClientDep,
    SessionDep,
    require_api_key,
    require_known_courses,
)
from kms.api.schemas import SearchResponse
from kms.retrieval.search import search

# Låset gäller varje endpoint i den här filen
router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/search")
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
