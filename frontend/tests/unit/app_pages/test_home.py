# test_home.py - knappen i nätet på första sidan
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend/app_pages/home.py: the way from the web to the question view.
The web is replaced by the choice its button sends.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client
import kms_frontend.topic_web as topic_web

APP = str(Path(api_client.__file__).with_name("app.py"))


# ===== 1: ask() sparar varje fråga =====
@pytest.fixture
def ask_calls(monkeypatch):
    calls = []

    def fake_ask(client, question, k, courses):
        calls.append((question, courses))
        return {"answer": "Bella är en kanin.", "sources": []}

    monkeypatch.setattr(api_client, "ask", fake_ask)
    return calls


# ===== 2: Öppnar första sidan med ett klick på knappen =====
def click_in_the_web(monkeypatch, topic, courses):
    choice = {"topic": topic, "courses": courses}
    monkeypatch.setattr(topic_web, "show_topic_web", lambda: choice)
    at = AppTest.from_file(APP).run()
    assert not at.exception
    return at


# ===== 3: Ett ämne ställs som fråga, en gång, i kurserna som följde med =====
@pytest.mark.parametrize(
    ("topic", "courses"), [("Bella", []), ("dbt", ["sql"]), ("Linux", ["linux"])]
)
def test_topic_is_asked_once_in_its_courses(monkeypatch, ask_calls, topic, courses):
    at = click_in_the_web(monkeypatch, topic, courses)
    at.run()

    assert ask_calls == [(f"Explain the basics of {topic}.", courses)]
    assert at.multiselect[0].value == courses


# ===== 4: En kurs förväljs, och användaren skriver frågan själv =====
def test_course_is_selected_without_asking(monkeypatch, ask_calls):
    at = click_in_the_web(monkeypatch, None, ["sql", "saknas"])

    # Kursen som API't inte känner till faller bort
    assert at.multiselect[0].value == ["sql"]
    assert ask_calls == []
