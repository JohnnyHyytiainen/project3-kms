# quiz.py - quiz/flashcard sidan
# Kod: Engelska
# Kommentarer: Svenska

"""
The quiz view.

The user picks a course, topic and a language in the sidebar and gets a quiz.
The quiz lives in session_state during the visit, the API is called once per quiz.
"""

import streamlit as st

from kms_frontend.api_client import ApiError, create_quiz
from kms_frontend.cache import get_client, load_courses
from kms_frontend.components import plain_text, source_card


# ===== CONSTANTS =====
NUM_QUESTIONS = 5  # antal frågor per quiz
LANGUAGES = ["Swedish", "English"]  # godkända språk


# ====== VALDA ALTERNATIV ======
def save_answer(option: str) -> None:
    """
    Saves the clicked in options as the answer to the card on the screen.
    """
    quiz = st.session_state.quiz
    quiz["answers"][quiz["position"]] = option


def next_question() -> None:
    """
    Moves on to the first question without an answer.
    """
    quiz = st.session_state.quiz
    # Lika många svar som besvarade kort
    # dubbelklick ska ge samma position igen
    quiz["position"] = len(quiz["answers"])


# ===== KORTET - en fråga i taget + alternativen =====
def show_card(quiz: dict) -> None:
    """
    Draws the question at the current position.
    Without an answer it has one button per option.

    With an answer it shows the correct option,
        a wrong choice,
        the explanation,
        the source and the button to move on.
    """
    position = quiz["position"]
    question = quiz["questions"][position]
    total = len(quiz["questions"])
    st.caption(f"Question {position + 1} of {total}")
    st.subheader(plain_text(question["question"]), anchor=False)

    # get() ger None så länge kortet saknar svar
    chosen = quiz["answers"].get(position)
    if chosen is None:
        for option in question["options"]:
            # args skickas in i save_answer() vid klick
            st.button(
                plain_text(option),
                on_click=save_answer,
                args=(option,),
                width="stretch",
            )
        return

    # Samma ordning som knapparna hade
    for option in question["options"]:
        if option == question["correct_answer"]:
            st.success(plain_text(option), icon=":material/check:")
        elif option == chosen:
            st.error(plain_text(option), icon=":material/close:")
        else:
            st.button(plain_text(option), disabled=True, width="stretch")
    show_explanation(question)
    label = "Next question" if position + 1 < total else "See the result"
    st.button(label, on_click=next_question, type="primary")


# ===== FÖRKLARINGEN - delas av kortet + resultatet =====
def show_explanation(question: dict) -> None:
    """
    Draws why the correct option is right, with the source below.
    """
    st.markdown(plain_text(question["explanation"]))
    source = question["source"]
    source_card(source, title=f"Source: {source['filename']}")


# ===== RESULTATET - poängen + de missade frågorna =====
def show_result(quiz: dict) -> None:
    """
    Draws the score, and one box per missed question with the chosen option,
    the correct option, the explanation and the source.
    """
    # Frågorna där svaret skiljer sig från facit, var och en med det valda svaret
    missed = []
    for position, question in enumerate(quiz["questions"]):
        chosen = quiz["answers"][position]
        if chosen != question["correct_answer"]:
            missed.append((question, chosen))

    total = len(quiz["questions"])
    st.subheader(f"{total - len(missed)} of {total} correct", anchor=False)
    if missed:
        st.caption("Questions or topics to look at again")
    for question, chosen in missed:
        with st.container(border=True):
            st.markdown(f"##### {plain_text(question['question'])}")
            st.error(plain_text(chosen), icon=":material/close:")
            st.success(plain_text(question["correct_answer"]), icon=":material/check:")
            show_explanation(question)


# ===== 1: CLIENT ur cachen, samma klient som alla sidor delar =====
client = get_client()


# ===== 2: Valen i sidomenyn =====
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
    # låst knapp tills det finns en kurs att fråga om
    start = st.button("Create quiz", type="primary", disabled=not course_list)


# ===== 3: Körs endast i den run där knappen klickades =====
if start:
    try:
        with st.spinner("Writing the questions..."):
            result = create_quiz(
                client,
                course=course,
                # Tom ruta blir None, API't tar random delar
                topic=topic.strip() or None,
                count=NUM_QUESTIONS,
                language=language,
            )
    except ApiError as exc:
        st.error(str(exc))
    else:
        # Hela quizet byts i en tilldelning med nya frågor, inga svar, första kortet
        st.session_state.quiz = {
            "questions": result["questions"],
            "answers": {},
            "position": 0,
        }


# ===== 4: Vad som ritas avgörs av det sparade quizet =====
quiz = st.session_state.get("quiz")
if quiz is None:
    st.info(
        "Choose a course and a topic, or leave them empty, and create a small quiz."
    )
elif not quiz["questions"]:
    st.info(
        "No questions could be written from this material. Try another topic or call your parents."
    )
elif quiz["position"] < len(quiz["questions"]):
    show_card(quiz)
else:
    show_result(quiz)
