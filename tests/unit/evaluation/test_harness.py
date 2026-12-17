# test_harness.py - Tester för eval harness rena funktioner
# Kod: Engelska
# Kommentarer: Svenska

import pytest

from kms.evaluation.harness import EvaluationPair, split_by_answer, summarize_hits


# Helper function: par med valfritt ID + valfria källor
def make_pair(pair_id: str, sources: list[str]) -> EvaluationPair:
    return EvaluationPair(
        id=pair_id, question=f"Question {pair_id}", expected_sources=sources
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
