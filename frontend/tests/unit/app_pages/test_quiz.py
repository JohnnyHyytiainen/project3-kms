# test_quiz.py - Tester för quizsidan
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend/app_pages/quiz.py.

A fake replaces create_quiz(), the course list comes from conftest.py.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client
import kms_frontend.cache as cache
from kms_frontend.api_client import ApiError

QUIZ = str(Path(api_client.__file__).parent / "app_pages" / "quiz.py")

# Samma konstant som NUM_QUESTIONS i app_pages/quiz.py
NUM_QUESTIONS = 5


# ===== 1: Frågorna, samma fält som i svaret från /quiz =====
def make_question(number, options, correct_answer):
    return {
        "question": f"Question {number} about Bella",
        "options": options,
        "correct_answer": correct_answer,
        "explanation": f"Explanation {number}",
        "source": {
            "rank": 17,
            "filename": f"bella_{number}.md",
            "text": "Bella är en kanin.",
            "courses": ["python"],
            "source_type": "markdown",
            "source_location": None,
        },
    }


# Rätt svar har olika plats i varje fråga
QUESTIONS = [
    make_question(1, ["Cat", "Rabbit", "Dog", "Rooster"], "Rabbit"),
    make_question(2, ["Four paws", "Two paws", "Six paws", "No paws"], "Four paws"),
    make_question(3, ["A fin", "A trunk", "A beak", "Two long ears"], "Two long ears"),
]


# ===== 2: Fixture för create_quiz(), sparar valen och lämnar ut QUESTIONS =====
@pytest.fixture
def quiz_calls(monkeypatch):
    calls = []

    def fake_create_quiz(client, **choices):
        calls.append(choices)
        return {"questions": QUESTIONS}

    monkeypatch.setattr(api_client, "create_quiz", fake_create_quiz)
    return calls


# ===== 3: Kör sidan och klickar =====
def run_page():
    at = AppTest.from_file(QUIZ).run()
    assert not at.exception
    return at


def click(at, *labels):
    # Klickar på knapparna i ordning, sidan körs om efter varje klick
    for label in labels:
        next(button for button in at.button if button.label == label).click().run()
        assert not at.exception
    return at


def card_buttons(at):
    # Knapparna på själva sidan, sidomenyns knapp räknas inte med
    return [button.label for button in at.main.button]


# ===== 4: Sidladdningen =====
def test_page_loads_with_the_courses_and_without_a_quiz(quiz_calls, fake_courses):
    at = run_page()

    assert at.selectbox[0].options == fake_courses
    assert at.info[0].value.startswith("Choose a course")
    assert quiz_calls == []


# ===== 5: Valen skickas, ett tomt ämne blir None =====
@pytest.mark.parametrize(
    ("course", "topic", "sent_topic", "language"),
    [("sql", "  Bella ", "Bella", "English"), ("linux", "   ", None, "Swedish")],
)
def test_choices_are_sent_to_the_api(quiz_calls, course, topic, sent_topic, language):
    at = run_page()
    at.selectbox[0].set_value(course)
    at.text_input[0].set_value(topic)
    at.radio[0].set_value(language)
    click(at, "Create quiz")

    assert quiz_calls == [
        {
            "course": course,
            "topic": sent_topic,
            "count": NUM_QUESTIONS,
            "language": language,
        }
    ]


# ===== 6: Kortet före svaret, facit och källan syns först efter klicket =====
def test_card_shows_only_the_question_and_its_options(quiz_calls):
    at = click(run_page(), "Create quiz")

    assert at.subheader[0].value == "Question 1 about Bella"
    assert card_buttons(at) == QUESTIONS[0]["options"]
    assert not at.success
    assert not at.expander


# ===== 7: Rättningen, ett rätt och ett fel svar =====
@pytest.mark.parametrize(("chosen", "errors"), [("Rabbit", []), ("Dog", ["Dog"])])
def test_answer_is_corrected_with_explanation_and_source(quiz_calls, chosen, errors):
    at = click(run_page(), "Create quiz", chosen)

    assert [x.value for x in at.success] == ["Rabbit"]
    assert [x.value for x in at.error] == errors
    assert at.markdown[0].value == "Explanation 1"
    assert at.expander[0].label == "Source: bella_1.md"


# ===== 8: Hela quizet, poängen och de missade frågorna =====
@pytest.mark.parametrize(
    ("answers", "score", "missed", "sources"),
    [
        (["Rabbit", "Four paws", "Two long ears"], "3 of 3 correct", [], []),
        (
            ["Dog", "Four paws", "A fin"],
            "1 of 3 correct",
            ["Dog", "A fin"],
            ["Source: bella_1.md", "Source: bella_3.md"],
        ),
    ],
)
def test_result_shows_the_score_and_the_missed_questions(
    quiz_calls, answers, score, missed, sources
):
    first, second, third = answers
    at = click(run_page(), "Create quiz", first, "Next question", second)
    click(at, "Next question", third, "See the result")

    assert at.subheader[0].value == score
    assert [x.value for x in at.error] == missed
    assert [x.label for x in at.expander] == sources
    # Alla kort kom ur ett enda anrop
    assert len(quiz_calls) == 1


# ===== 9: Ett nytt quiz börjar om på första kortet =====
def test_new_quiz_starts_without_the_old_answers(quiz_calls):
    at = click(run_page(), "Create quiz", "Dog", "Next question", "Create quiz")

    assert at.subheader[0].value == "Question 1 about Bella"
    assert card_buttons(at) == QUESTIONS[0]["options"]
    assert len(quiz_calls) == 2


# ===== 10: Understreck ritas som de är, och svaret rättas mot originaltexten =====
def test_dunder_names_are_escaped_and_corrected(monkeypatch):
    question = make_question(1, ["__str__", "__init__", "a_b", "c"], "__init__")
    monkeypatch.setattr(
        api_client, "create_quiz", lambda client, **choices: {"questions": [question]}
    )
    at = click(run_page(), "Create quiz")
    assert card_buttons(at)[:2] == [r"\_\_str\_\_", r"\_\_init\_\_"]

    click(at, r"\_\_init\_\_", "See the result")
    assert at.subheader[0].value == "1 of 1 correct"


# ===== 11: Inga frågor =====
def test_quiz_without_questions_shows_a_message(monkeypatch):
    monkeypatch.setattr(
        api_client, "create_quiz", lambda client, **choices: {"questions": []}
    )
    at = click(run_page(), "Create quiz")

    assert at.info[0].value.startswith("No questions could be written")
    assert not at.subheader


# ===== 12: ApiError från /quiz, quizet på skärmen står kvar =====
@pytest.mark.parametrize(
    "message", ["API can't be reached right now.", "Answer took too long. Try again."]
)
def test_api_error_is_shown_above_the_quiz_in_progress(
    monkeypatch, quiz_calls, message
):
    at = click(run_page(), "Create quiz", "Rabbit", "Next question")

    def failing_create_quiz(client, **choices):
        raise ApiError(message)

    monkeypatch.setattr(api_client, "create_quiz", failing_create_quiz)
    click(at, "Create quiz")

    assert at.error[0].value == message
    assert at.subheader[0].value == "Question 2 about Bella"


# ===== 13: Kurslistan kan inte hämtas, knappen är låst =====
def test_course_list_error_locks_the_button(monkeypatch, quiz_calls):
    def failing_get_courses(client):
        raise ApiError("API can't be reached right now.")

    monkeypatch.setattr(cache, "get_courses", failing_get_courses)
    at = run_page()

    assert at.sidebar.error[0].value == "API can't be reached right now."
    assert at.sidebar.button[0].disabled
