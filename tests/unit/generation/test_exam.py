# test_exam.py - Tester för förhöret i kms.generation.exam och prompten i exam_instructions
# Kod: Engelska
# Kommentarer: Svenska
#
# Del 1: generate_exam_question() med modellen utbytt
# A1: Källorna, språket och ämnet ska nå modellen. Två uppsättningar av values
# B1: En fråga utan källa går tillbaka till modellen och det andra försöket lämnas ut.
# DeepSeek skrev en sån fråga om Docker volumes 2026-12-22 vid test.
#
# C1: Tom lista ger None, ämnet finns inte i källorna.
# D1: En fråga som pekar på en källa som saknas ska ge None.

import pytest

from exam_fakes import exam_model
from kms.generation.exam import generate_exam_question, question_agent
from kms.retrieval.search import SearchHit


def create_hit(rank, filename, source_type, text):
    """
    A hit made by hand, the prompt reads rank, filename, source_type and text.
    """
    return SearchHit(
        rank=rank,
        distance=None,
        text=text,
        document_id=rank,
        chunk_index=0,
        filename=filename,
        source_type=source_type,
        courses=["python"],
        source_location=None,
    )


HITS = [
    create_hit(1, "slides_bella.pdf", "pdf", "Bella is a rabbit."),
    create_hit(2, "bella_lesson.md", "transcript", "Bella likes world domination."),
]


# ====== Del 1: generate_exam_question() ======
# A1:
@pytest.mark.parametrize(
    ("language", "topic", "expected_end"),
    [
        ("English", "rabbits", "Write one question in English. Topic: rabbits"),
        ("Swedish", None, "Write one question in Swedish."),
    ],
)
def test_sources_and_order_reach_the_model(language, topic, expected_end):
    prompts = []
    answer = {"questions": [{"question": "What does Bella like?", "source": 2}]}

    with question_agent.override(model=exam_model(answer, prompts=prompts)):
        question = generate_exam_question(HITS, language=language, topic=topic)

    assert "[1] slides_bella.pdf (pdf)\nBella is a rabbit." in prompts[0]
    assert (
        "[2] bella_lesson.md (transcript)\nBella likes world domination." in prompts[0]
    )
    assert prompts[0].endswith(expected_end)
    assert (question.question, question.source) == ("What does Bella like?", 2)


# B1:
def test_question_without_a_source_goes_back_to_the_model():
    first = {"questions": [{"question": "What does Bella like?", "source": None}]}
    second = {"questions": [{"question": "What is Bella?", "source": 1}]}

    with question_agent.override(model=exam_model(first, second)):
        question = generate_exam_question(HITS, language="English")

    assert (question.question, question.source) == ("What is Bella?", 1)


# C1:
def test_no_question_when_the_sources_do_not_cover_the_topic():
    with question_agent.override(model=exam_model({"questions": []})):
        question = generate_exam_question(HITS, language="English", topic="Kafka")

    assert question is None


# D1:
def test_question_with_a_missing_source_is_dropped():
    # Två källor och en fråga som pekar på en tredje
    answer = {"questions": [{"question": "Who is Bella?", "source": 3}]}

    with question_agent.override(model=exam_model(answer)):
        question = generate_exam_question(HITS, language="English")

    assert question is None
