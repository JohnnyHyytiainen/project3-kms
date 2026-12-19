# rerank.py
# Omranknings script: Grundens egen cross encoder väljer vilka träffar som når min svarsmodell
# Kod: Engelska
# Kommentarer: Svenska

"""
RERANKING step between the search and the answer model.
search() function fetches RERANK_CANDIDATES hits from ChromaDB.
Hits with identical text are collapsed into one hit. That hit then,
carries the other documents as copies, and the bge-reranker-v2-m3 model
at Grunden scores every pair of question and hit in one call.

The caller keeps the top hits in the new order.
"""

import time

import httpx2
from pydantic import BaseModel

from kms.config import settings
from kms.embedding.constants import BATCH_SIZE, GRUNDEN_BASE_URL, MAX_RETRIES
from kms.retrieval.search import SearchHit

# Grunden har satt ett tak för anrop med statuskod 422 vid 33 texter.
# Jag håller mig till MAX 32 texter per anrop, samma som embeddingen
RERANK_CANDIDATES = BATCH_SIZE
# Sek per anrop innan timeout. Högst uppmätt har varit ~1 sek än så länge
RERANK_TIMEOUT = 60


# ====== 1: Klient - Skapas EN GÅNG i lifespan ======
def get_rerank_client() -> httpx2.Client:
    """
    The HTTP client for Grundens /rerank.

    Client is created once and shared just like the OpenAI client.

    base_url + "/rerank" == https://api.grunden.ai/v1/rerank
    """
    return httpx2.Client(
        base_url=GRUNDEN_BASE_URL,
        headers={"Authorization": f"Bearer {settings.GRUNDEN_API_KEY}"},
        timeout=RERANK_TIMEOUT,
    )


# ====== 2: Collapsing - en träff per text, kopiorna följer med ======
# Följer industry standard mönster. Duplicates slås ihop till EN text
# och kopiorna följer med den. Sökmotorer kallar det för collapsing.
class SourceCopy(BaseModel):
    """
    Another document with the same chunk text. Its filename and courses stay visible.
    """

    document_id: int
    filename: str
    courses: list[str]


# Ärver alla fält ur SearchHit. /search lämnar ut SearchHit, /ask lämnar ut RerankedHit
class RerankedHit(SearchHit):
    copies: list[SourceCopy] = []


def collapse_duplicate_texts(hits: list[SearchHit]) -> list[RerankedHit]:
    """
    One hit per text, in ChromaDBs order. The first hit with a text is kept, and every later
    hit with the same text from another document is added to its copies.
    """
    # dict behåller ordningen nycklarna lades in i, alltså Chromas ordning
    kept_by_text: dict[str, RerankedHit] = {}
    for hit in hits:
        kept = kept_by_text.get(hit.text)
        if kept is None:
            kept_by_text[hit.text] = RerankedHit(**hit.model_dump())
            continue
        # Samma dokument två gånger är ingen kopia. Varje dokument står en gång
        known_ids = {kept.document_id} | {copy.document_id for copy in kept.copies}
        if hit.document_id not in known_ids:
            kept.copies.append(
                SourceCopy(
                    document_id=hit.document_id,
                    filename=hit.filename,
                    courses=hit.courses,
                )
            )
    return list(kept_by_text.values())


# ====== 3: Omrankningen ======
def rerank(
    question: str, hits: list[SearchHit], *, client: httpx2.Client
) -> list[RerankedHit]:
    """
    Collapses duplicate texts and reranks the rest with Grunden's cross-encoder in one call.
    Returns the hits with the highest score first, with new ranks starting at 1.

    On 429 the call is made again up to MAX_RETRIES, after waiting as long as Retry-After says.
    """
    unique = collapse_duplicate_texts(hits)
    if len(unique) > RERANK_CANDIDATES:
        raise ValueError(
            f"{len(unique)} texts, Grunden takes at most {RERANK_CANDIDATES} per call"
        )
    # Inga träffar ger inget anrop. Grunden ska aldrig få en tom lista
    if not unique:
        return []

    payload = {"query": question, "texts": [hit.text for hit in unique]}
    for attempt in range(1, MAX_RETRIES + 1):
        response = client.post("/rerank", json=payload)
        # Allt utom 429 avgörs av raise_for_status. Sista försöket väntar inte
        if response.status_code != 429 or attempt == MAX_RETRIES:
            break
        time.sleep(float(response.headers.get("Retry-After", "5")))
    # 4xx och 5xx blir httpx2.HTTPStatusError, också ett 429 efter sista försöket
    response.raise_for_status()

    # Högst poäng först, index pekar på platsen i texts, alltså i unique
    scored = sorted(response.json(), key=lambda item: item["score"], reverse=True)
    return [
        unique[item["index"]].model_copy(update={"rank": new_rank})
        for new_rank, item in enumerate(scored, start=1)
    ]
