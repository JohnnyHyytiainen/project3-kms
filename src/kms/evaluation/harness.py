# harness.py - Evaluation harness script.
# Mäter hämtningen mot eval-setet
# Kod: Engelska
# Kommentarer: Svenska

"""
The evaluation step in the project. Every question in the evaluation set goes through search() once with
RERANK_CANDIDATES hits, and two orders of the same hits are compared against the documents the answer is in:
- chroma: the first MAX_K hits in ChromaDB's order, the order /search returns.
- reranked: the first MAX_K hits after rerank(), the order /ask sends to the answer model.

Two measurements per order, both on DOCUMENTS and NOT on text:
- Hit rate@k: The share of the questions with at least one expected document in TOP k.
- MRR: Mean of 1 / rank of the first expected document, 0 when none came up.

K counts CHUNKS and not documents. One document can take one or more places in top k.
A reranked hit counts for its own document and for every document it carries as a copy.

The time of every rerank() call is summarized after the measurements.

A question with an empty expected_sources has no answer in the corpus.
Those questions are listed separately and are outside both measurements.
"""

import statistics
import sys
import time
from pathlib import Path

from pydantic import BaseModel, ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from kms.config import settings
from kms.embedding.constants import COLLECTION_NAME
from kms.embedding.embed import (
    get_chroma_client,
    get_openai_client,
    require_embedding_ready,
)
from kms.ingestion.ingest import load_known_paths
from kms.retrieval.rerank import (
    RERANK_CANDIDATES,
    RerankedHit,
    get_rerank_client,
    rerank,
)
from kms.retrieval.search import SearchHit, search

# Körs direkt ifrån root som rebuild och reconcile scripten
EVAL_DIR = Path("eval")

# EN sökning per fråga med största K. De mindre K räknas ur samma lista.
K_VALUES = (1, 3, 5, 10)
MAX_K = max(K_VALUES)


# ========== 1: Formen på ETT av paren =========
# Använder Pydantic för att validera fälten, om ett fält saknas, har fel typ så stoppas raden
class EvaluationPair(BaseModel):
    id: str
    question: str
    expected_sources: list[str]


# ========== 2: Laddaren ==========
# Funktion som laddar mina pairs
def load_pairs(path: Path) -> list[EvaluationPair]:
    """
    Reads ONE pair per line. Fails LOUDLY and FAST with file, line number and on DUPLICATED id.

    The SAME id twice makes the before and after result impossible to compare.
    """
    pairs: list[EvaluationPair] = []
    # Välj encoding då Windows default INTE är utf-8 och å/ä/ö kommer leda till att saker kraschar/går sönder
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue  # En tom rad sist i filen ska vara ofarligt
            try:
                pairs.append(EvaluationPair.model_validate_json(line))
            except ValidationError as e:
                # Trasig JSON, BOM eller fel fält(Field) ska ALLA hamna här, MED radnummer.
                raise ValueError(f"{path}, line {line_no}: {e}") from e

    ids = [pair.id for pair in pairs]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"{path}: duplicate IDs {duplicates}")
    return pairs


# ====== 2B: SPLITTER ======
# Delar svaren i grupper, med och utan svar
def split_by_answer(
    pairs: list[EvaluationPair],
) -> tuple[list[EvaluationPair], list[EvaluationPair]]:
    """
    Splits answers into two categories.

    Questions WITH an answer in corpus,
    questions WITHOUT an answer in corpus.

    ONLY questions WITH an answer count in hit rate@k + MRR.
    """
    with_answer = [pair for pair in pairs if pair.expected_sources]
    without_answer = [pair for pair in pairs if not pair.expected_sources]
    return with_answer, without_answer


# ========== 3: source_path -> dokumentet ==========
# Funktion för mina FÖRVÄNTADE dokument
def expected_documents(
    session: Session, pairs: list[EvaluationPair]
) -> dict[str, set[int]]:
    """
    Function that translates every expected source_path to its document_id,
    in the SAME database that the search READS from.

    Fails with EVERY unknown path and not just the first by design.
    """
    # Samma fråga som ingestion använder. Dvs: source_path -> document_id för ALLA filer
    known_paths = load_known_paths(session)

    unknown = sorted(
        {s for pair in pairs for s in pair.expected_sources if s not in known_paths}
    )
    if unknown:
        raise ValueError("Unknown source_path in eval set:\n" + "\n".join(unknown))

    # En mängd per fråga: kopior av samma fil blir exakt SAMMA document_id och räknas endast en gång
    return {pair.id: {known_paths[s] for s in pair.expected_sources} for pair in pairs}


# ========== 4: EN fråga ==========
# Funktion för att ranka min FÖRSTA hit
def first_hit_rank(hits: list[SearchHit], expected: set[int]) -> int | None:
    """
    Rank of the first hit whose document, or one of its copies, IS expected. None = Nothing in top K.
    """
    for hit in hits:
        documents = {hit.document_id}
        # En omrankad träff bär de andra dokumenten med samma text som kopior.
        # Texten når modellen en gång, och den gäller för alla dokumenten
        if isinstance(hit, RerankedHit):
            documents |= {copy.document_id for copy in hit.copies}
        if documents & expected:
            return hit.rank
    return None


# ========== 5: Måtten ==========
# Funktion för att summera alla mått.
# Hit rate och MRR
def summarize_hits(ranks: list[int | None]) -> dict[str, float]:
    """Hit rate@k for every k in K_VALUES and MRR over MAX_K."""
    n = len(ranks)
    scores = {}
    for k in K_VALUES:
        # En träff på plats nummer 4 räknas för k=5 och k=10, men inte för k=1 eller för k=3
        scores[f"hit_rate@{k}"] = sum(1 for r in ranks if r is not None and r <= k) / n
    # Ingen träff ger 0, därför bör summan delas med ALLA frågor och inte bara för träffarna
    scores[f"mrr@{MAX_K}"] = sum(1 / r for r in ranks if r is not None) / n
    return scores


# ========== 5B: Omrankarens tid ==========
# Funktion för tiden per anrop till Grunden
def summarize_seconds(seconds: list[float]) -> dict[str, float]:
    """Mean, median and max of the rerank() calls, in seconds."""
    return {
        "mean": statistics.mean(seconds),
        "median": statistics.median(seconds),
        "max": max(seconds),
    }


# ========== 6: Körningen av allting ==========
# Funktion för att köra allting
def run_eval(filename: str) -> dict[str, dict[str, float]]:
    """
    Runs every pair in eval/<FILENAME> through search() and rerank(), prints both orders side by side
    and returns their scores.
    """
    pairs = load_pairs(EVAL_DIR / filename)
    with_answer, without_answer = split_by_answer(pairs)

    # Samma motor som lifespan i kms.api.main: samma modell, samma samling
    engine = create_engine(settings.database_url)
    openai_client = get_openai_client()
    rerank_client = get_rerank_client()
    collection = get_chroma_client().get_collection(
        COLLECTION_NAME, embedding_function=None
    )
    # Fel nyckel eller fel dimensioner stoppas här, innan den ens når första frågan
    require_embedding_ready(openai_client)

    chroma_ranks: list[int | None] = []
    reranked_ranks: list[int | None] = []
    seconds: list[float] = []
    # EN session för både översättning OCH sökning - Samma databasläge
    with Session(engine) as session:
        expected_by_id = expected_documents(session, pairs)
        for pair in with_answer:
            # Taket ur Chroma, samma kandidater som /ask hämtar.
            # Båda ordningarna räknas ur SAMMA träffar
            candidates = search(
                pair.question,
                RERANK_CANDIDATES,
                session=session,
                openai_client=openai_client,
                collection=collection,
            )
            started = time.perf_counter()
            reranked = rerank(pair.question, candidates, client=rerank_client)
            seconds.append(time.perf_counter() - started)

            # Bara de MAX_K första räknas. En träff på plats 20 får aldrig nå mrr@10
            expected = expected_by_id[pair.id]
            chroma_rank = first_hit_rank(candidates[:MAX_K], expected)
            reranked_rank = first_hit_rank(reranked[:MAX_K], expected)
            chroma_ranks.append(chroma_rank)
            reranked_ranks.append(reranked_rank)
            # "-" innebär att inget förväntat dokument kom upp i topp MAX_k
            shown_chroma = chroma_rank if chroma_rank is not None else "-"
            shown_reranked = reranked_rank if reranked_rank is not None else "-"
            # flush: genom tee syns varje rad direkt
            print(
                f"{pair.id} chroma {shown_chroma:>2} reranked {shown_reranked:>2} "
                f"{pair.question}",
                flush=True,
            )
    engine.dispose()
    rerank_client.close()

    scores = {
        "chroma": summarize_hits(chroma_ranks),
        "reranked": summarize_hits(reranked_ranks),
    }
    print(
        f"\n{filename}: {len(with_answer)} questions with answer, "
        f"{RERANK_CANDIDATES} candidates"
    )
    print(f"  {'':<14} {'chroma':>8} {'reranked':>8}")
    for name in scores["chroma"]:
        print(
            f"  {name:<14} {scores['chroma'][name]:>8.2f} "
            f"{scores['reranked'][name]:>8.2f}"
        )

    timing = summarize_seconds(seconds)
    print(
        f"\nrerank: {len(seconds)} calls, mean {timing['mean']:.2f} s, "
        f"median {timing['median']:.2f} s, max {timing['max']:.2f} s"
    )

    # Frågorna utan svar listas separat
    if without_answer:
        print(f"\n{filename}: {len(without_answer)} questions without answer")
        for pair in without_answer:
            print(f"{pair.id} {pair.question}")
    return scores


if __name__ == "__main__":
    # dev.jsonl som standard. test.jsonl bara när den anges
    run_eval(sys.argv[1] if len(sys.argv) > 1 else "dev.jsonl")
