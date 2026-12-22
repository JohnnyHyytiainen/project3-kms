# test_exam.py - Tester för förhörets sida
# Kod: Engelska
# Kommentarer: Svenska

"""Fakes replace the two exam calls, the course list comes from conftest.py."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client
from kms_frontend.api_client import ApiError

EXAM = str(Path(api_client.__file__).parent / "app_pages" / "exam.py")

NO_QUESTION = {"question": None, "source": None}


def make_question(number):
    return {
        "question": f"Question {number} about Bella",
        "source": {
            "rank": 1,
            "document_id": number,
            "chunk_index": 7,
            "filename": f"bella_{number}.md",
            "text": "Bella plans world domination.",
            "courses": ["python"],
            "source_type": "markdown",
            "source_location": None,
        },
    }


# ===== 1: Attrapperna, testet byter svaren genom listorna =====
class FakeExam:
    """Hands out the next question and the next grade, an ApiError in a list is raised."""

    def __init__(self):
        self.questions = [make_question(number) for number in (1, 2, 3)]
        self.grades = []
        self.question_calls = []
        self.grade_calls = []

    @staticmethod
    def next_from(waiting):
        answer = waiting.pop(0)
        if isinstance(answer, ApiError):
            raise answer
        return answer

    def get_exam_question(self, client, **choices):
        self.question_calls.append(choices)
        return self.next_from(self.questions)

    def grade_exam_answer(self, client, **choices):
        self.grade_calls.append(choices)
        return self.next_from(self.grades)


@pytest.fixture
def fake(monkeypatch):
    fake = FakeExam()
    monkeypatch.setattr(api_client, "get_exam_question", fake.get_exam_question)
    monkeypatch.setattr(api_client, "grade_exam_answer", fake.grade_exam_answer)
    return fake


def make_grade(verdict):
    return {"feedback": f"Bella says {verdict}", "verdict": verdict}


# ===== 2: Kör sidan, klickar och svarar =====
def run_page():
    at = AppTest.from_file(EXAM).run()
    assert not at.exception
    return at


def click(at, *labels):
    for label in labels:
        next(button for button in at.button if button.label == label).click().run()
        assert not at.exception
    return at


def answer(at, text):
    at.text_area[0].set_value(text)
    return click(at, "Submit answer")


def page_buttons(at):
    return [button.label for button in at.main.button]


# ===== 3: Starten =====
def test_page_loads_with_the_courses_and_without_an_exam(fake, fake_courses):
    at = run_page()

    assert at.selectbox[0].options == fake_courses
    assert at.info[0].value.startswith("Choose a course")
    assert fake.question_calls == []


@pytest.mark.parametrize(
    ("course", "topic", "sent_topic", "language"),
    [("sql", "  Bella ", "Bella", "English"), (None, "   ", None, "Swedish")],
)
def test_start_sends_the_choices(fake, course, topic, sent_topic, language):
    at = run_page()
    at.selectbox[0].set_value(course)
    at.text_input[0].set_value(topic)
    at.radio[0].set_value(language)
    click(at, "Start exam")

    assert fake.question_calls == [
        {"course": course, "topic": sent_topic, "language": language, "history": []}
    ]
    assert at.subheader[0].value == "Question 1 about Bella"
    # Källan visar svaret, den syns först efter rättningen
    assert not at.expander
    assert page_buttons(at) == ["Submit answer"]


def test_no_first_question_asks_for_another_topic(fake):
    fake.questions = [NO_QUESTION]
    at = click(run_page(), "Start exam")

    assert at.info[0].value.startswith("No question could be written")


def test_error_at_start_keeps_the_exam_in_progress(fake):
    fake.questions = [make_question(1), ApiError("Answer took too long. Try again.")]
    at = click(run_page(), "Start exam", "Start exam")

    assert at.error[0].value == "Answer took too long. Try again."
    assert at.subheader[0].value == "Question 1 about Bella"


# ===== 4: Rättningen, en ruta per omdöme =====
@pytest.mark.parametrize(
    ("verdict", "box"),
    [("correct", "success"), ("partly correct", "warning"), ("incorrect", "error")],
)
def test_answer_is_graded_in_the_box_of_its_verdict(fake, verdict, box):
    fake.grades = [make_grade(verdict)]
    at = answer(click(run_page(), "Start exam"), " She is the boss ")

    boxes = {name: at.get(name) for name in ("success", "warning", "error")}
    assert [name for name, drawn in boxes.items() if drawn] == [box]
    assert f"Bella says {verdict}" in boxes[box][0].value
    assert at.expander[0].label == "Source: bella_1.md"
    assert page_buttons(at) == ["Next question", "Finish exam"]
    assert fake.grade_calls == [
        {
            "question": "Question 1 about Bella",
            "answer": "She is the boss",
            "source": make_question(1)["source"],
            "language": "Swedish",
        }
    ]


def test_empty_answer_is_never_sent(fake):
    at = answer(click(run_page(), "Start exam"), "   ")

    assert at.warning[0].value == "Write an answer first."
    assert fake.grade_calls == []


def test_error_while_grading_keeps_the_question_and_the_answer(fake):
    fake.grades = [ApiError("API can't be reached right now."), make_grade("correct")]
    at = answer(click(run_page(), "Start exam"), "She is the boss")

    assert at.error[0].value == "API can't be reached right now."
    assert at.subheader[0].value == "Question 1 about Bella"
    assert at.text_area[0].value == "She is the boss"

    click(at, "Submit answer")
    assert len(at.success) == 1


def test_new_exam_starts_with_an_empty_box(fake):
    fake.grades = [ApiError("API can't be reached right now.")]
    at = answer(click(run_page(), "Start exam"), "She is the boss")
    click(at, "Start exam")

    assert at.subheader[0].value == "Question 2 about Bella"
    assert at.text_area[0].value == ""


# ===== 5: Historiken följer med till nästa fråga, språket från starten står kvar =====
def test_next_question_gets_the_earlier_turns(fake):
    fake.grades = [make_grade("incorrect"), make_grade("correct")]
    at = answer(click(run_page(), "Start exam"), "A cat")
    at.radio[0].set_value("English")
    at = answer(click(at, "Next question"), "The boss")
    click(at, "Next question")

    assert [call["language"] for call in fake.question_calls] == ["Swedish"] * 3
    assert fake.question_calls[2]["history"] == [
        {
            "question": "Question 1 about Bella",
            "answer": "A cat",
            "verdict": "incorrect",
            "feedback": "Bella says incorrect",
        },
        {
            "question": "Question 2 about Bella",
            "answer": "The boss",
            "verdict": "correct",
            "feedback": "Bella says correct",
        },
    ]
    assert at.subheader[0].value == "Question 3 about Bella"
    assert at.text_area[0].value == ""


def test_no_next_question_can_be_tried_again(fake):
    fake.questions = [make_question(1), NO_QUESTION, make_question(2)]
    fake.grades = [make_grade("correct")]
    at = answer(click(run_page(), "Start exam"), "The boss")

    click(at, "Next question")
    assert at.info[0].value.startswith("No new question")
    assert page_buttons(at) == ["Next question", "Finish exam"]

    click(at, "Next question")
    assert at.subheader[0].value == "Question 2 about Bella"


# ===== 6: Resultatet =====
def test_result_shows_the_score_and_the_missed_questions(fake):
    fake.grades = [make_grade(v) for v in ("correct", "partly correct", "incorrect")]
    at = answer(click(run_page(), "Start exam"), "The boss")
    at = answer(click(at, "Next question"), "Almost")
    at = answer(click(at, "Next question"), "A cat")
    click(at, "Finish exam")

    assert at.subheader[0].value == "1 of 3 correct"
    assert not at.success
    assert len(at.warning) == len(at.error) == 1
    assert [x.label for x in at.expander] == [
        "Source: bella_2.md",
        "Source: bella_3.md",
    ]


def test_finish_in_the_middle_of_a_question_counts_the_graded_ones(fake):
    fake.grades = [make_grade("correct")]
    at = answer(click(run_page(), "Start exam"), "The boss")
    click(at, "Next question", "Finish exam")

    assert at.subheader[0].value == "1 of 1 correct"
    assert not at.expander
