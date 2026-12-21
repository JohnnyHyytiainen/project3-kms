# test_ask.py - Tester för frågesidan
# Kod: Engelska
# Kommentarer: Svenska


"""
Tests for kms_frontend/app_pages/ask.py.

Fakes replace ask()-endpoint and the course list.
"""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client
import kms_frontend.cache as cache
from kms_frontend.api_client import ApiError


ASK = str(Path(api_client.__file__).parent / "app_pages" / "ask.py")

# Samma konstant som NUM_SOURCES i app_pages/ask.py
NUM_SOURCES = 5

KEY = "k" * 32

COURSES = ["aiops", "linux", "sql"]

# Två sources, använder samma fält som i svaret från /ask för att source_card() ska kunna rita dom
SOURCES = [
    {
        "rank": 1,
        "filename": "lektion_01.pdf",
        "text": "Första chunken.",
        "courses": ["sql"],
        "source_type": "pdf",
        "source_location": {"page": 26},
        "copies": [],
    },
    {
        "rank": 2,
        "filename": "anteckningar.md",
        "text": "Andra chunken.",
        "courses": ["linux"],
        "source_type": "markdown",
        "source_location": {"heading": None, "line_start": 1, "line_end": 4},
        "copies": [],
    },
]


# ===== 1: Testerna körs i en tom folder med egna variabler och tom cache =====
@pytest.fixture(autouse=True)
def page_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KMS_API_URL", "http://localhost:8000")
    monkeypatch.setenv("KMS_API_KEY", KEY)
    monkeypatch.delenv("KMS_API_TIMEOUT", raising=False)
    # Caches lever genom hela testprocessen, client i cache_resource + kurslistan i cache_data
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()


# ===== 2: fixture för kurslistan ======
@pytest.fixture(autouse=True)
def fake_courses(monkeypatch):
    def fake_get_courses(client):
        return COURSES

    # load_courses() slår upp get_courses i cache.py scriptet
    monkeypatch.setattr(cache, "get_courses", fake_get_courses)


# ====== 3: Fixture för ask(), sparar frågan, k och kurserna =====
@pytest.fixture
def ask_calls(monkeypatch):
    calls = []

    def fake_ask(client, question, k, courses):
        calls.append({"question": question, "k": k, "courses": courses})
        return {"answer": f"Svar på: {question}", "sources": SOURCES}

    monkeypatch.setattr(api_client, "ask", fake_ask)
    return calls


# ===== 4: Kör sidan och ställer en fråga =====
def run_page():
    at = AppTest.from_file(ASK).run()
    assert not at.exception
    return at


def ask_question(at, question):
    # Skriver en fråga i chattrutan och skickar
    at.chat_input[0].set_value(question).run()
    assert not at.exception
    return at


# ===== 5: Sidladdningen =====
def test_page_loads_with_the_courses_and_without_asking(ask_calls):
    at = run_page()

    assert at.multiselect[0].options == COURSES
    assert not at.chat_message
    assert ask_calls == []


# ===== 6: En fråga, två värden =====
@pytest.mark.parametrize("question", ["Vad är ETL?", "Hur fungerar ELT??"])
def test_question_is_sent_and_answer_shown(ask_calls, question):
    at = ask_question(run_page(), question)

    # Inget val av course == tom lista och söker i alla kurser
    assert ask_calls == [{"question": question, "k": NUM_SOURCES, "courses": []}]
    question_bubble, answer_bubble = at.chat_message
    assert question_bubble.markdown[0].value == question
    assert answer_bubble.markdown[0].value == f"Svar på: {question}"
    # Rubriken med Sources först, sen ett kort per källa
    assert [x.label for x in answer_bubble.expander] == [
        "Sources",
        "[1] lektion_01.pdf",
        "[2] anteckningar.md",
    ]


# ===== 7: Vald kurs/er skickas med frågan, två värden =====
@pytest.mark.parametrize("courses", [["sql"], ["aiops", "linux"]])
def test_chosen_courses_are_sent_with_the_question(ask_calls, courses):
    at = run_page()
    at.multiselect[0].set_value(courses).run()
    ask_question(at, "Vad är ETL?")

    assert ask_calls[0]["courses"] == courses


# ===== 8: Historiken skrivs om i varje körning  =====
def test_history_keeps_every_question_and_answer_in_order(ask_calls):
    at = ask_question(ask_question(run_page(), "Vad är ETL?"), "Vad är ELT?")

    assert [(x.name, x.markdown[0].value) for x in at.chat_message] == [
        ("user", "Vad är ETL?"),
        ("assistant", "Svar på: Vad är ETL?"),
        ("user", "Vad är ELT?"),
        ("assistant", "Svar på: Vad är ELT?"),
    ]


# ===== 9: ApiError från /ask-endpoint sparas som svar och står kvar, två värden =====
@pytest.mark.parametrize(
    "message", ["API can't be reached right now.", "Answer took too long. Try again."]
)
def test_api_error_is_shown_and_kept_in_the_history(monkeypatch, message):
    def failing_ask(client, question, k, courses):
        raise ApiError(message)

    monkeypatch.setattr(api_client, "ask", failing_ask)
    at = ask_question(ask_question(run_page(), "Vad är ETL?"), "Vad är ELT?")

    assert [x.name for x in at.chat_message] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    answers = [x for x in at.chat_message if x.name == "assistant"]
    # Första error ska stå kvar efter nästa fråga
    assert [x.error[0].value for x in answers] == [message, message]
    assert not any(x.markdown for x in answers)


# ===== 10: Kurslistan kan inte hämtas, en fråga ska ändå fungera =====
def test_course_list_error_is_shown_and_a_question_still_works(monkeypatch, ask_calls):
    def failing_get_courses(client):
        raise ApiError("API can't be reached right now.")

    monkeypatch.setattr(cache, "get_courses", failing_get_courses)
    at = ask_question(run_page(), "Vad är ETL?")

    assert at.sidebar.error[0].value == "API can't be reached right now."
    assert at.multiselect[0].options == []
    assert ask_calls[0]["courses"] == []
