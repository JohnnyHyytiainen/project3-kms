# test_answers_evaluation.py
# Kod: Engelska
# Kommentarer: Svenska

from kms.evaluation.answers_evaluation import format_answer
from kms.retrieval.search import SearchHit


# Helper function: en träff med valfri rank
def make_hit(rank: int) -> SearchHit:
    return SearchHit(
        rank=rank,
        distance=0.1 * rank,
        text=f"Chunk text {rank}",
        document_id=rank,
        chunk_index=0,
        filename=f"file_{rank}.md",
        source_type="markdown",
        courses=["data_platform"],
        source_location=None,
    )


def test_format_answer_with_answer_shows_rank_and_crag_line():
    hits = [make_hit(1), make_hit(2)]

    text = format_answer(
        "q001", "Question q001", hits, 2, "Answer [2].", has_answer=True
    )
    lines = text.splitlines()

    assert "q001  expected document reached the model: yes, rank 2" in lines
    # Raden för bedömningen står sist
    assert lines[-1] == "Grounded: _   Label: _"


def test_format_answer_without_answer_shows_rejected_line():
    hits = [make_hit(1)]

    text = format_answer(
        "q111", "Question q111", hits, None, "Sources are missing.", has_answer=False
    )
    lines = text.splitlines()

    assert "q111  no answer in the corpus" in lines
    assert lines[-1] == "Rejected: _"
    # En fråga utan svar får varken rank eller CRAG-rad
    assert "Label" not in text
