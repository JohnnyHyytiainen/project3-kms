# exam.py - förhöret
# Kod: Engelska
# Kommentarer: Svenska

"""One open question at a time, the written answer is graded by the model."""

import streamlit as st

from kms_frontend.api_client import ApiError, get_exam_question, grade_exam_answer
from kms_frontend.cache import get_client, load_courses
from kms_frontend.components import plain_text, source_card

LANGUAGES = ["Swedish", "English"]
# Samma gränser som i API't
MAX_ANSWER = 2000
MAX_HISTORY = 30
HISTORY_FIELDS = ("question", "answer", "verdict", "feedback")

VERDICT_BOXES = {
    "correct": (st.success, "Correct", ":material/check:"),
    "partly correct": (st.warning, "Partly correct", ":material/remove:"),
    "incorrect": (st.error, "Incorrect", ":material/close:"),
}


# ===== 1: Nästa fråga =====
def fetch_question(exam: dict) -> None:
    """Puts the next question in the exam, chosen by the model from the earlier turns."""
    history = [
        {field: turn[field] for field in HISTORY_FIELDS}
        for turn in exam["turns"][-MAX_HISTORY:]
    ]
    with st.spinner("Writing the question..."):
        body = get_exam_question(
            client,
            course=exam["course"],
            topic=exam["topic"],
            language=exam["language"],
            history=history,
        )
    exam["question"] = body["question"]
    exam["source"] = body["source"]


def finish_exam() -> None:
    st.session_state.exam["finished"] = True


# ===== 2: Rubriken, samma före och efter svaret =====
def show_heading(exam: dict, number: int, question: str) -> None:
    parts = [f"Question {number}", exam["course"] or "All courses", exam["topic"]]
    st.caption(plain_text(" · ".join(part for part in parts if part)))
    st.subheader(plain_text(question), anchor=False)


# ===== 3: Frågan och rutan för svaret =====
def show_question(exam: dict) -> None:
    """Draws the question, and grades the answer when it is submitted."""
    show_heading(exam, len(exam["turns"]) + 1, exam["question"])
    # Namnet följer frågan, en ny fråga får en tom ruta
    with st.form(f"answer_{exam['question']}", border=False):
        answer = st.text_area(
            "Your answer",
            max_chars=MAX_ANSWER,
            placeholder="Answer in your own words, in Swedish or English",
        )
        submitted = st.form_submit_button("Submit answer", type="primary")
    if exam["turns"]:
        st.button("Finish exam", on_click=finish_exam)
    if not submitted:
        return
    if not answer.strip():
        st.warning("Write an answer first.")
        return
    try:
        with st.spinner("Reading your answer..."):
            grade = grade_exam_answer(
                client,
                question=exam["question"],
                answer=answer.strip(),
                source=exam["source"],
                language=exam["language"],
            )
    except ApiError as exc:
        st.error(str(exc))
        return
    exam["turns"].append(
        {
            "question": exam["question"],
            "source": exam["source"],
            "answer": answer.strip(),
            **grade,
        }
    )
    exam["question"] = None
    st.rerun()


# ===== 4: Rättningen, delas av varvet och resultatet =====
def show_grade(turn: dict) -> None:
    box, label, icon = VERDICT_BOXES[turn["verdict"]]
    st.caption("Your answer")
    st.markdown(plain_text(turn["answer"]))
    box(f"**{label}**  \n{plain_text(turn['feedback'])}", icon=icon)
    source_card(turn["source"], title=f"Source: {turn['source']['filename']}")


def show_turn(exam: dict) -> None:
    """Draws the last graded answer and the way on."""
    turn = exam["turns"][-1]
    show_heading(exam, len(exam["turns"]), turn["question"])
    show_grade(turn)
    with st.container(horizontal=True):
        go_on = st.button("Next question", type="primary")
        st.button("Finish exam", on_click=finish_exam)
    if not go_on:
        return
    try:
        fetch_question(exam)
    except ApiError as exc:
        st.error(str(exc))
        return
    if exam["question"] is None:
        st.info("No new question this time. Try again or finish the exam.")
        return
    st.rerun()


# ===== 5: Resultatet =====
def show_result(exam: dict) -> None:
    """Draws the score and every answer that was not fully correct."""
    verdicts = [turn["verdict"] for turn in exam["turns"]]
    st.subheader(
        f"{verdicts.count('correct')} of {len(verdicts)} correct", anchor=False
    )
    missed = [turn for turn in exam["turns"] if turn["verdict"] != "correct"]
    if missed:
        st.caption("Questions or topics to look at again")
    for turn in missed:
        with st.container(border=True):
            st.markdown(f"##### {plain_text(turn['question'])}")
            show_grade(turn)


client = get_client()


# ===== 6: Valen i sidomenyn =====
with st.sidebar:
    try:
        course_list = load_courses(client)
    except ApiError as exc:
        st.error(str(exc))
        course_list = []
    # Ingen vald kurs ger None, API't tar då alla kurser
    course = st.selectbox(
        "Course (optional)",
        options=course_list,
        index=None,
        placeholder="All courses",
    )
    topic = st.text_input("Topic (optional)", placeholder="Random parts")
    language = st.radio("Language", options=LANGUAGES, horizontal=True)
    start = st.button("Start exam", type="primary", disabled=not course_list)


# ===== 7: Ett nytt förhör ersätter det gamla först när frågan har kommit =====
if start:
    new_exam = {
        "course": course,
        "topic": topic.strip() or None,
        "language": language,
        "turns": [],
        "question": None,
        "source": None,
        "finished": False,
    }
    try:
        fetch_question(new_exam)
    except ApiError as exc:
        st.error(str(exc))
    else:
        st.session_state.exam = new_exam


# ===== 8: Vad som ritas =====
exam = st.session_state.get("exam")
if exam is None:
    st.info("Choose a course and a topic, or leave them empty, and start an exam.")
elif exam["finished"]:
    show_result(exam)
elif exam["question"] is not None:
    show_question(exam)
elif exam["turns"]:
    show_turn(exam)
else:
    st.info("No question could be written from this material. Try another topic.")
