# answers_evaluation.py - Script för att utvärdera output svaren ifrån LLM
# Kör eval settets frågor genom samma väg som /ask och skriver ut svaren för mänsklig granskning och bedömning.
# Kod: Engelska
# Kommentarer: Svenska

"""
Runs every question in the evaluation set through the same path as POST /ask:
search() with RERANK_CANDIDATES, rerank() and the top ASK_K hits, then generate_answer().
Prints one block per question with the sources the model got and its answer,
for manual inspection and grading.

Grading by hand per question, with the labels from CRAG(Meta, 2024):
- Grounded: yes or no. Every claim in the answer is supported by its SOURCES.

- Label: perfect (1), acceptable (0.5), missing (0) or incorrect (-1).
    - Perfect: Answers the question and nothing is made up.
    - Acceptable: A useful but semi-incomplete/incomplete answer.
    - Missing: Says the sources are missing and answers nothing.
    - Incorrect: A wrong or made up answer.

Questions without answer in corpus are graded on one line:
- Rejected: Yes or No
    - Yes: The answer says the source is missing, can point towards related material in sources.
    - No: Answer presents related material or general knowledge as the answer to the question.
"""

import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from kms.config import settings
from kms.embedding.constants import COLLECTION_NAME
from kms.embedding.embed import (
    get_chroma_client,
    get_openai_client,
    require_embedding_ready,
)
from kms.evaluation.harness import (
    EVAL_DIR,
    expected_documents,
    first_hit_rank,
    load_pairs,
    split_by_answer,
)
from kms.generation.agent import generate_answer
from kms.retrieval.rerank import RERANK_CANDIDATES, get_rerank_client, rerank
from kms.retrieval.search import SearchHit, search

ASK_K = 5

SEPARATOR = "=" * 80


# ========== 1: EN fråga som text ==========
def format_answer(
    pair_id: str,
    question: str,
    hits: list[SearchHit],
    rank: int | None,
    answer: str,
    *,
    has_answer: bool,
) -> str:
    """
    Formats one question, the sources the model got and its answer as plain text.
    A question with an answer in the corpus gets the lines for Grounded and Label,
    a question without answer gets the line for Rejected.
    """
    if has_answer:
        # rank = platsen för första förväntade dokumentet.
        # None = inget av dom når fram till modellen
        reached = f"yes, rank {rank}" if rank is not None else "no"
        header = f"{pair_id}  expected document reached the model: {reached}"
        # Label täcker också "underlag saknas" (missing)
        grading = "Grounded: _   Label: _"
    else:
        # Inget förväntat dokument finns. Rätt beteende är att säga att underlag saknas
        header = f"{pair_id}  no answer in the corpus"
        grading = "Rejected: _"

    lines = [SEPARATOR, header, f"Question: {question}", "", "Sources:"]
    # Samma numrering som modellen såg i build_prompt(): [1] är träffen med rank 1
    for hit in hits:
        lines.append(f"[{hit.rank}] {hit.filename} (distance {hit.distance:.3f})")
        lines.append(hit.text)
        lines.append("")
    lines += ["Answer:", answer, "", grading]
    return "\n".join(lines)


# ========== 2: Körningen av allting ==========
def run_answers(filename: str) -> None:
    """
    Runs every pair of questions in eval/filename through search() and generate_answer().

    Questions with an answer comes first, questions without last.
    """
    # Likadan delning som harnessen. Tom expected_sources == Inget svar hittas i materialet
    with_answer, without_answer = split_by_answer(load_pairs(EVAL_DIR / filename))

    engine = create_engine(settings.database_url)
    openai_client = get_openai_client()
    rerank_client = get_rerank_client()
    collection = get_chroma_client().get_collection(
        COLLECTION_NAME, embedding_function=None
    )
    require_embedding_ready(openai_client)

    reached = 0
    with Session(engine) as session:
        # Bara frågorna med svar har förväntade dokument att slå upp
        expected_by_id = expected_documents(session, with_answer)
        for pair in with_answer:
            # Samma väg som /ask: taket ur Chroma, omrankaren väljer de ASK_K första
            candidates = search(
                pair.question,
                RERANK_CANDIDATES,
                session=session,
                openai_client=openai_client,
                collection=collection,
            )
            hits = rerank(pair.question, candidates, client=rerank_client)[:ASK_K]
            rank = first_hit_rank(hits, expected_by_id[pair.id])
            if rank is not None:
                reached += 1
            # Ett anrop till svarsmodellen per fråga, samma funktion som /ask använder
            answer = generate_answer(pair.question, hits)
            # flush: genom tee syns varje svar direkt, inte först när körningen är klar
            text = format_answer(
                pair.id, pair.question, hits, rank, answer, has_answer=True
            )
            print(text, flush=True)

        for pair in without_answer:
            # Samma väg som /ask: taket ur Chroma, omrankaren väljer de ASK_K första
            candidates = search(
                pair.question,
                RERANK_CANDIDATES,
                session=session,
                openai_client=openai_client,
                collection=collection,
            )
            hits = rerank(pair.question, candidates, client=rerank_client)[:ASK_K]
            answer = generate_answer(pair.question, hits)
            text = format_answer(
                pair.id, pair.question, hits, None, answer, has_answer=False
            )
            print(text, flush=True)
    engine.dispose()
    rerank_client.close()

    print(SEPARATOR)
    print(
        f"{filename}: {len(with_answer)} questions with answer, "
        f"expected document reached the model in {reached}"
    )
    print(f"{filename}: {len(without_answer)} questions without answer")


if __name__ == "__main__":
    run_answers(sys.argv[1] if len(sys.argv) > 1 else "dev.jsonl")
