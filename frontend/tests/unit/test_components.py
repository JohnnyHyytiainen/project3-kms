# test_components.py - tester för sidans components(tänk constants) som sidor delar
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend.components.
AppTest runs a small page that uses one part.
"""

import pytest
from streamlit.testing.v1 import AppTest


# ===== 1: En liten sida som enbart visar kursväljaren ======
def picker_page(course_list):
    # AppTest kör funktionen som ett standalone script, så importer står INNE i funktionen
    import streamlit as st

    from kms_frontend.components import course_picker

    # Valet ska sparas så att testet kan läsa vad sidan fick tillbaka
    st.session_state["chosen"] = course_picker(course_list)


def run_picker(course_list):
    at = AppTest.from_function(picker_page, args=(course_list,))
    return at.run()


# ====== 2: Kursväljaren =====
@pytest.mark.parametrize("course_list", [["sql"], ["aiops", "linux"]])
def test_course_picker_offers_the_given_courses(course_list):
    at = run_picker(course_list)
    assert at.multiselect[0].options == course_list


def test_course_picker_returns_no_courses_before_a_choice():
    at = run_picker(["aiops", "linux", "sql"])
    assert at.session_state["chosen"] == []


def test_course_picker_returns_the_chosen_courses():
    at = run_picker(["aiops", "linux", "sql"])
    at.multiselect[0].select("aiops").select("sql").run()
    assert at.session_state["chosen"] == ["aiops", "sql"]
