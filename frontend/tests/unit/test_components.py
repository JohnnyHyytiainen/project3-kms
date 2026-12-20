# test_components.py - tester för sidans components(tänk constants) som sidor delar
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend.components.
AppTest runs a small page that uses one part.
"""

import pytest
from streamlit.testing.v1 import AppTest

from kms_frontend.components import format_location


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


# ===== 3: Platsen i filen, en form per typ ur extraktionen =====
@pytest.mark.parametrize(
    ("source_type", "location", "expected"),
    [
        ("pdf", {"page": 26}, "page 26"),
        ("pdf", {"page": 3, "ocr": True}, "page 3"),
        (
            "markdown",
            {"heading": "1. Docker", "line_start": 6, "line_end": 9},
            "1. Docker, lines 6-9",
        ),
        ("markdown", {"heading": None, "line_start": 1, "line_end": 4}, "lines 1-4"),
        ("transcript", {"timestamp": "06:09"}, "at 06:09"),
        ("transcript", {"timestamp": "13:37"}, "at 13:37"),
    ],
)
def test_format_location_writes_the_place_for_each_type(
    source_type, location, expected
):
    assert format_location(source_type, location) == expected


@pytest.mark.parametrize(
    ("source_type", "location"), [("pdf", None), ("video", {"frame": 12})]
)
def test_format_location_is_empty_without_a_known_place(source_type, location):
    assert format_location(source_type, location) == ""
