# test_quiz.py - Tester för quizet i kms.generation.quiz och prompten i quiz_instructions
# Kod: Engelska
# Kommentarer: Svenska
#
# Del 1: Formen på en fråga, QuizQuestion
# A1: En bokstav som rätt svar nekas. DeepSeek skrev så i ett helt quiz om Bella 2026-12-22.
# B1: Ett kort svar som är riktig text godkänns.
# C1: Det rätta svaret får inte stå bland de felaktiga, vyn jämför texten.
# D1: En bokstav framför texten tas bort från alla fyra alternativen.
#
# Del 2: generate_quiz() med modellen utbytt
# A2: Källorna, antalet, språket och ämnet når modellen. Två uppsättningar av värden.
# B2: Ett nekat quiz går tillbaka till modellen, och det andra försöket lämnas ut.
# C2: En fråga som pekar på en källa som saknas faller bort.

import pytest
from pydantic import ValidationError

from kms.generation.quiz import QuizQuestion, generate_quiz, quiz_agent
from kms.retrieval.search import SearchHit
from quiz_fakes import make_question, quiz_model


def create_hit(rank, filename, source_type, text):
    """A hit made by hand, the prompt reads rank, filename, source_type and text."""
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
    create_hit(2, "bella_lesson.md", "transcript", "Bella likes carrots."),
]


# ====== Del 1: Formen på en fråga ======
# A1:
@pytest.mark.parametrize("letter", ["A", "b)", "C."])
def test_letter_as_correct_answer_is_rejected(letter):
    with pytest.raises(ValidationError, match="correct_answer is a letter"):
        QuizQuestion(**make_question(correct_answer=letter))


# B1:
@pytest.mark.parametrize("answer", ["OVER", "2", "ls", "A rabbit"])
def test_short_correct_answer_is_accepted(answer):
    question = QuizQuestion(**make_question(correct_answer=answer))

    assert question.correct_answer == answer


# C1:
def test_correct_answer_among_the_wrong_ones_is_rejected():
    wrong_answers = ["A cat", "A rabbit", "A dog"]

    with pytest.raises(ValidationError, match="same text"):
        QuizQuestion(**make_question(wrong_answers=wrong_answers))


# D1:
@pytest.mark.parametrize("mark", [".", ")"])
def test_label_is_removed_from_every_option(mark):
    question = QuizQuestion(
        **make_question(
            correct_answer=f"A{mark} A rabbit",
            wrong_answers=[f"B{mark} A cat", f"C{mark} A dog", f"D{mark} A rooster"],
        )
    )

    assert question.correct_answer == "A rabbit"
    assert question.wrong_answers == ["A cat", "A dog", "A rooster"]


# ====== Del 2: generate_quiz() ======
# A2:
@pytest.mark.parametrize(
    ("count", "language", "topic", "expected_end"),
    [
        (3, "English", "rabbits", "Write 3 questions in English. Topic: rabbits"),
        (7, "Swedish", None, "Write 7 questions in Swedish."),
    ],
)
def test_sources_and_order_reach_the_model(count, language, topic, expected_end):
    prompts = []

    with quiz_agent.override(model=quiz_model([make_question()], prompts=prompts)):
        generate_quiz(HITS, count=count, language=language, topic=topic)

    assert "[1] slides_bella.pdf (pdf)\nBella is a rabbit." in prompts[0]
    assert "[2] bella_lesson.md (transcript)\nBella likes carrots." in prompts[0]
    assert prompts[0].endswith(expected_end)


# B2:
def test_rejected_quiz_goes_back_to_the_model():
    first = [make_question(correct_answer="A")]
    second = [make_question(question="Who is Bella?")]

    with quiz_agent.override(model=quiz_model(first, second)):
        questions = generate_quiz(HITS, count=1, language="English")

    assert [q.question for q in questions] == ["Who is Bella?"]


# C2:
def test_question_with_a_missing_source_is_dropped():
    # Två källor, och en fråga som pekar på en tredje
    answer = [make_question(source=number) for number in (1, 2, 3)]

    with quiz_agent.override(model=quiz_model(answer)):
        questions = generate_quiz(HITS, count=3, language="English")

    assert [q.source for q in questions] == [1, 2]
