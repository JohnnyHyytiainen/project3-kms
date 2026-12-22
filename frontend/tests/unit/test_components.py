# test_components.py - tester för sidans components(tänk constants) som sidor delar
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend.components.
AppTest runs a small page that uses one part.
"""

import pytest
from streamlit.testing.v1 import AppTest

from kms_frontend.components import format_location, plain_text


# ===== 1: En liten sida som enbart visar kursväljaren ======
def picker_page(course_list):
    # AppTest kör funktionen som ett standalone script, så importer står INNE i funktionen
    import streamlit as st

    from kms_frontend.components import course_picker

    # Valet ska sparas så att testet kan läsa vad sidan fick tillbaka
    st.session_state["chosen"] = course_picker(course_list)


def run_picker(course_list):
    at = AppTest.from_function(picker_page, args=(course_list,)).run()
    # Samma kontroll som run_card(), ett fel i sidan blir annars bara ett element
    assert not at.exception
    return at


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


# ===== 4: Text som visas tecken för tecken =====
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("__init__", r"\_\_init\_\_"),
        ("Bella har 4 tassar", "Bella har 4 tassar"),
        # Kod mellan backticks lämnas orörd, texten runt den skyddas
        ("`__init__` och __str__", r"`__init__` och \_\_str\_\_"),
        ("Kör\n```python\nbella_hop()\n```", "Kör\n```python\nbella_hop()\n```"),
    ],
)
def test_plain_text_escapes_punctuation_outside_code(text, expected):
    assert plain_text(text) == expected


# ===== 5: Källkortet =====
def card_page(source, title):
    # Samma mönster som picker_page, importerna står inne i funktionen
    from kms_frontend.components import source_card

    source_card(source, title)


def make_source(**changes):
    """
    A source shaped like one in the answer from /ask, with the given fields changed.
    """
    source = {
        "rank": 1,
        "filename": "lektion_01.pdf",
        "text": "Första chunken.",
        "courses": ["sql"],
        "source_type": "pdf",
        "source_location": {"page": 26},
        "copies": [],
    }
    return {**source, **changes}


def run_card(source, title=None):
    at = AppTest.from_function(card_page, args=(source, title)).run()
    # AppTest fångar ett fel i sidan och ritar det så att varje körning kontrolleras
    assert not at.exception
    return at


@pytest.mark.parametrize(
    ("rank", "filename"), [(1, "lektion_01.pdf"), (4, "anteckningar.md")]
)
def test_source_card_shows_rank_and_filename_as_title_and_the_text(rank, filename):
    at = run_card(make_source(rank=rank, filename=filename, text="En chunk."))
    assert at.expander[0].label == f"[{rank}] {filename}"
    assert at.text[0].value == "En chunk."


def test_source_card_shows_the_given_title():
    at = run_card(make_source(), title="Source: bella.md")
    assert at.expander[0].label == "Source: bella.md"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"courses": ["sql", "aiops"], "source_location": {"page": 3, "ocr": True}},
            "sql, aiops · pdf · page 3 · OCR",
        ),
        (
            {
                "courses": ["linux"],
                "source_type": "markdown",
                "source_location": {"heading": None, "line_start": 1, "line_end": 4},
            },
            "linux · markdown · lines 1-4",
        ),
        ({"source_location": None}, "sql · pdf"),
    ],
)
def test_source_card_writes_course_type_place_and_ocr(changes, expected):
    at = run_card(make_source(**changes))
    assert at.caption[0].value == expected


def test_source_card_lists_the_copies():
    copies = [{"document_id": 7, "filename": "kopia.pdf", "courses": ["linux", "sql"]}]
    at = run_card(make_source(copies=copies))
    assert at.caption[1].value == "Same text in kopia.pdf (linux, sql)"


def test_source_card_works_without_copies_from_search():
    source = make_source()
    del source["copies"]
    at = run_card(source)
    # Bara raden med kurs, typ och plats
    assert len(at.caption) == 1
