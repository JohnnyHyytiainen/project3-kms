# test_topic_web.py - nätets data
# Kod: Engelska
# Kommentarer: Svenska

"""
Tests for kms_frontend/topic_web. The data in web.json has to hold together,
because the browser draws a link between two nodes it looks up by id.
"""

import json

import pytest

from kms_frontend.topic_web import FOLDER, load_web


@pytest.fixture
def web():
    return load_web()


# ===== 1: Varje koppling går från en kurs till en nod som finns =====
def test_every_link_joins_two_known_nodes(web):
    courses = {course["id"] for course in web["courses"]}
    topics = {topic["id"] for topic in web["topics"]}

    assert {link["from"] for link in web["links"]} <= courses
    assert {link["to"] for link in web["links"]} <= courses | topics


# ===== 2: Alla noder hänger ihop med något =====
def test_every_node_has_a_link(web):
    linked = {link[end] for link in web["links"] for end in ("from", "to")}

    assert {node["id"] for node in web["courses"] + web["topics"]} == linked


# ===== 3: Bubblan skriver "22 of 63 files", det första talet ryms i det andra =====
def test_a_link_never_counts_more_files_than_the_course_has(web):
    files = {course["id"]: course["files"] for course in web["courses"]}

    assert all(0 < link["files"] <= files[link["from"]] for link in web["links"])


# ===== 4: Varje ämnesgrupp har en färg i graph.js =====
def test_every_group_has_a_color(web):
    script = (FOLDER / "graph.js").read_text(encoding="utf-8")
    colors = script.split("const COLORS = {")[1].split("}")[0]

    assert all(f"{topic['group']}:" in colors for topic in web["topics"])


# ===== 5: Bella: å, ä och ö i en beskrivning kommer fram oförändrade =====
def test_load_web_reads_the_folder_it_is_given(tmp_path):
    bella = {"id": "bella", "name": "Bella", "about": "Kaninen som äter grönkål"}
    (tmp_path / "web.json").write_text(
        json.dumps({"topics": [bella]}, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "logo.webp").write_bytes(b"logo")

    web = load_web(tmp_path)

    assert web["topics"] == [bella]
    assert web["logo"] == "data:image/webp;base64,bG9nbw=="
