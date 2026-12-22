# test_app.py - sidans ram
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend/app.py. AppTest runs the frame without a browser and
switches between the views in the menu.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import kms_frontend.api_client as api_client

# Ramens script, hittat genom paketet så att Path ska fungera oavsett vart testet än körs från
APP = str(Path(api_client.__file__).with_name("app.py"))

# Förhörets sida
QUIZ = "app_pages/quiz.py"


# ===== 1: Kör ramen =====
def run_app():
    at = AppTest.from_file(APP).run()
    # AppTest fångar ett fel i sidan
    assert not at.exception
    return at


# ===== 2: Frågevyn är startsidan =====
def test_app_opens_on_the_question_view():
    at = run_app()

    # Chattrutan finns endast i frågevyn
    assert len(at.chat_input) == 1


# ===== 3: Förhöret går att nå direkt från menyn =====
def test_quiz_view_opens_from_the_menu():
    at = run_app()
    # switch_page kastar ValueError om en sida inte står i menyn
    at.switch_page(QUIZ).run()

    assert not at.exception
    assert not at.chat_input
    # Knappen finns endast i quizvyn
    assert at.button[0].label == "Create quiz"


# ===== 4: Fel config ska syns på båda sidorna =====
@pytest.mark.parametrize(
    ("name", "value"), [("KMS_API_URL", "localhost:8000"), ("KMS_API_KEY", "for-kort")]
)
def test_bad_setting_shows_on_every_view(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    at = AppTest.from_file(APP).run()

    assert name in at.exception[0].value
    assert not at.chat_input

    # Ramen hämtar klienten före vyn, så felet syns även här
    at.switch_page(QUIZ).run()
    assert name in at.exception[0].value
