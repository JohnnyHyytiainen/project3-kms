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
# E1: Tidigare varv når modellen mellan källorna och beställningen, i ordningen de hände.
#
# Del 2: generate_exam_grade() med modellen utbytt
# A2: Källan, frågan, svaret och språket når modellen. Två uppsättningar av värden.
# B2: Ett omdöme utanför de tre går tillbaka till modellen, och det andra försöket lämnas ut.
# C2: feedback står före verdict i formen. Med omvänd ordning fick ett halvt svar
#     om Docker volumes correct 2026-12-22.

import pytest

from exam_fakes import exam_model
from kms.generation.exam import (
    ExamGrade,
    generate_exam_grade,
    generate_exam_question,
    grade_agent,
    question_agent,
)
from kms.generation.exam_instructions import ExamTurn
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


# E1:
def test_earlier_turns_reach_the_model_in_order():
    prompts = []
    history = [
        ExamTurn(
            question="Who is Bella?",
            answer="A cat",
            verdict="incorrect",
            feedback="Bella is a rabbit.",
        ),
        ExamTurn(
            question="What does Bella want?",
            answer="The world",
            verdict="correct",
            feedback="World domination it is.",
        ),
    ]

    with question_agent.override(
        model=exam_model({"questions": []}, {"questions": []}, prompts=prompts)
    ):
        generate_exam_question(HITS, language="English", history=history)
        generate_exam_question(HITS, language="English")

    assert prompts[0].endswith(
        "Earlier questions in this exam:\n\n"
        "Question: Who is Bella?\n"
        "Student's answer: A cat\n"
        "Verdict: incorrect\n"
        "Feedback: Bella is a rabbit.\n\n"
        "Question: What does Bella want?\n"
        "Student's answer: The world\n"
        "Verdict: correct\n"
        "Feedback: World domination it is.\n\n"
        "Write one question in English."
    )
    # Den första frågan i ett förhör har inga tidigare varv
    assert "Earlier questions" not in prompts[1]


# ====== Del 2: generate_exam_grade() ======
# A2:
@pytest.mark.parametrize(
    ("hit", "answer", "language", "expected_source"),
    [
        (HITS[0], "A dictator", "English", "slides_bella.pdf (pdf)"),
        (HITS[1], "En kanin", "Swedish", "bella_lesson.md (transcript)"),
    ],
)
def test_source_question_and_answer_reach_the_model(
    hit, answer, language, expected_source
):
    prompts = []
    grade = {"feedback": "Bella is a rabbit.", "verdict": "partly correct"}

    with grade_agent.override(model=exam_model(grade, prompts=prompts)):
        result = generate_exam_grade(
            hit, question="Who is Bella?", answer=answer, language=language
        )

    assert f"{expected_source}\n{hit.text}" in prompts[0]
    assert "Question: Who is Bella?" in prompts[0]
    assert f"Student's answer: {answer}" in prompts[0]
    assert prompts[0].endswith(f"Write the feedback in {language}.")
    assert (result.feedback, result.verdict) == ("Bella is a rabbit.", "partly correct")


# B2:
def test_unknown_verdict_goes_back_to_the_model():
    first = {"feedback": "Bella rules the world.", "verdict": "perfect"}
    second = {"feedback": "Bella rules the world.", "verdict": "correct"}

    with grade_agent.override(model=exam_model(first, second)):
        result = generate_exam_grade(
            HITS[1], question="Who is Bella?", answer="The boss", language="English"
        )

    assert result.verdict == "correct"


# C2:
def test_feedback_is_written_before_the_verdict():
    assert list(ExamGrade.model_fields) == ["feedback", "verdict"]
