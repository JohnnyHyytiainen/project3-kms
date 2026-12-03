# test_app.py - frågesidan
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend/app.py. AppTest runs the page without a browser, and a fake
replaces ask() and records what the page sent.
"""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client
from kms_frontend.api_client import ApiError

# Sidans skript, hittat genom paketet så att sökvägen håller i vilken mapp testet än körs
APP = str(Path(api_client.__file__).with_name("app.py"))

# Samma värde som NUM_SOURCES i app.py och k i API'ts AskRequest
NUM_SOURCES = 5

KEY = "k" * 32

SOURCES = [
    {"rank": 1, "filename": "lektion_01.pdf", "text": "Första chunken."},
    {"rank": 2, "filename": "anteckningar.md", "text": "Andra chunken."},
]


# ===== 1: Varje test körs i en tom mapp med egna variabler och tom cache =====
@pytest.fixture(autouse=True)
def page_env(monkeypatch, tmp_path):
    # app.py läser .env ur arbetskatalogen. Testet körs i en tom mapp och sätter variablerna själv
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KMS_API_URL", "http://localhost:8000")
    monkeypatch.setenv("KMS_API_KEY", KEY)
    monkeypatch.delenv("KMS_API_TIMEOUT", raising=False)
    # Cachen lever i hela testprocessen, så varje test börjar och slutar med en tom cache
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


# ===== 2: Attrappen för ask(), sparar frågan och k =====
@pytest.fixture
def ask_calls(monkeypatch):
    calls = []

    def fake_ask(client, question, k):
        calls.append({"question": question, "k": k})
        return {"answer": f"Svar på: {question} [1] [2]", "sources": SOURCES}

    # Skriptet hämtar ask ur modulen vid varje körning och får då attrappen
    monkeypatch.setattr(api_client, "ask", fake_ask)
    return calls


# --- 3: Skriver frågan och trycker Ask, som en användare ---
def ask_question(at, question):
    at.text_input[0].input(question)
    return at.button[0].click().run()


# ===== 4: Sidladdningen =====
def test_page_loads_without_calling_the_api(ask_calls):
    at = AppTest.from_file(APP).run()

    assert not at.exception
    assert at.title[0].value == "KMS"
    assert ask_calls == []


# ===== 5: En fråga, två värden =====
@pytest.mark.parametrize(
    "question", ["Vad är ETL?", "Hur fungerar medallion-arkitekturen?"]
)
def test_question_is_sent_and_answer_shown(ask_calls, question):
    at = ask_question(AppTest.from_file(APP).run(), question)

    assert ask_calls == [{"question": question, "k": NUM_SOURCES}]
    assert at.markdown[0].value == f"Svar på: {question} [1] [2]"
    # En expander per källa, i samma ordning och med samma nummer som i svaret
    assert [x.label for x in at.expander] == [
        "[1] lektion_01.pdf",
        "[2] anteckningar.md",
    ]
    assert [x.text[0].value for x in at.expander] == [
        "Första chunken.",
        "Andra chunken.",
    ]


# ===== 6: ApiError visar meningen som felruta, två värden =====
@pytest.mark.parametrize(
    "message", ["API can't be reached right now.", "Answer took too long. Try again."]
)
def test_api_error_is_shown_as_error(monkeypatch, message):
    def failing_ask(client, question, k):
        raise ApiError(message)

    monkeypatch.setattr(api_client, "ask", failing_ask)
    at = ask_question(AppTest.from_file(APP).run(), "Vad är ETL?")

    assert at.error[0].value == message
    assert not at.markdown
    assert not at.expander
    assert not at.exception


# ===== 7: Fel konfiguration syns när sidan laddas, och formuläret visas inte =====
@pytest.mark.parametrize(
    ("name", "value"), [("KMS_API_URL", "localhost:8000"), ("KMS_API_KEY", "for-kort")]
)
def test_bad_setting_shows_at_page_load(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    at = AppTest.from_file(APP).run()

    assert name in at.exception[0].value
    assert not at.text_input
