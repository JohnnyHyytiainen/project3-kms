# ask.py
# POST /ask, en fråga in, svaret och dess källor ut
# Kod: Engelska
# Kommentarer: Svenska

from fastapi import APIRouter, Depends

from kms.api.dependencies import (
    CollectionDep,
    CourseTagsDep,
    EmbeddingClientDep,
    RerankerClientDep,
    SessionDep,
    require_api_key,
    require_known_courses,
)
from kms.api.schemas import AskRequest, AskResponse
from kms.generation.agent import generate_answer
from kms.retrieval.rerank import RERANK_CANDIDATES, rerank
from kms.retrieval.search import search

# Låset gäller varje endpoint i den här filen
router = APIRouter(dependencies=[Depends(require_api_key)])


# Param heter body och inte request för att request redan betyder något annat
@router.post("/ask")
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
    # Max taket ur Chroma, hur många requests(kandidater) Grunden tillåter per anrop som är mätt(32)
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
