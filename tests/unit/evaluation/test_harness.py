# test_harness.py - Tester för eval harness rena funktioner
# Kod: Engelska
# Kommentarer: Svenska

import pytest

from kms.evaluation.harness import (
    EvaluationPair,
    first_hit_rank,
    split_by_answer,
    summarize_hits,
    summarize_seconds,
)
from kms.retrieval.rerank import RerankedHit, SourceCopy


# Helper function: par med valfritt ID + valfria källor
def make_pair(pair_id: str, sources: list[str]) -> EvaluationPair:
    return EvaluationPair(
        id=pair_id, question=f"Question {pair_id}", expected_sources=sources
    )


# Helper function: omrankad träff med valfritt dokument + valfria kopior
def make_hit(rank: int, document_id: int, copies: list[int]) -> RerankedHit:
    return RerankedHit(
        rank=rank,
        distance=0.1 * rank,
        text=f"text {rank}",
        document_id=document_id,
        chunk_index=0,
        filename=f"doc_{document_id}.md",
        source_type="markdown",
        courses=["data_platform"],
        source_location=None,
        copies=[
            SourceCopy(document_id=c, filename=f"doc_{c}.md", courses=["data_platform"])
            for c in copies
        ],
    )


def test_split_by_answer_separates_empty_sources():
    pairs = [
        make_pair("q001", ["a.md"]),
        make_pair("q002", []),
        make_pair("q003", ["b.md", "c.md"]),
        make_pair("q004", []),
    ]

    with_answer, without_answer = split_by_answer(pairs)

    assert [pair.id for pair in with_answer] == ["q001", "q003"]
    assert [pair.id for pair in without_answer] == ["q002", "q004"]


def test_summarize_hits_counts_misses_in_denominator():
    # 4 frågor, träff på rank 1, miss, träff på rank 3, träff på rank 7
    ranks = [1, None, 3, 7]

    scores = summarize_hits(ranks)

    assert scores["hit_rate@1"] == pytest.approx(1 / 4)
    assert scores["hit_rate@3"] == pytest.approx(2 / 4)
    assert scores["hit_rate@5"] == pytest.approx(2 / 4)
    assert scores["hit_rate@10"] == pytest.approx(3 / 4)
    assert scores["mrr@10"] == pytest.approx((1 + 1 / 3 + 1 / 7) / 4)


def test_first_hit_rank_counts_a_copy_of_an_expected_document():
    # Rank 1 är ett annat dokument. Rank 2 bär det förväntade dokumentet 7 som kopia
    hits = [make_hit(1, 1, []), make_hit(2, 2, [7])]

    assert first_hit_rank(hits, {7}) == 2


def test_first_hit_rank_returns_none_without_expected_document():
    hits = [make_hit(1, 1, [3]), make_hit(2, 2, [])]

    assert first_hit_rank(hits, {7}) is None


def test_summarize_seconds_gives_mean_median_and_max():
    scores = summarize_seconds([0.2, 0.4, 0.9])

    assert scores == pytest.approx({"mean": 0.5, "median": 0.4, "max": 0.9})
