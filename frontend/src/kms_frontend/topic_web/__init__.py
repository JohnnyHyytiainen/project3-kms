# topic_web - nätet på första sidan
# Kod: Engelska
# Kommentarer: Svenska

"""
The web of courses and topics on the first page.

web.json holds the courses, the topics and the links between them.
graph.html, graph.css and graph.js draw it in the browser.
"""

import base64
import json
from pathlib import Path

import streamlit as st

FOLDER = Path(__file__).parent


def load_web(folder: Path = FOLDER) -> dict:
    """The courses, topics and links from web.json, with the logo as a data URL."""
    web = json.loads((folder / "web.json").read_text(encoding="utf-8"))
    logo = base64.b64encode((folder / "logo.webp").read_bytes()).decode()
    return {**web, "logo": f"data:image/webp;base64,{logo}"}


def show_topic_web() -> dict | None:
    """
    Draws the web, a click on a node or a link opens its description.

    Returns the topic and the courses in the run where the button
    in a description was clicked, None in every other run.
    """
    # Texten i filerna skickas till Streamlits egen funktion för komponenter
    parts = {
        part: (FOLDER / f"graph.{part}").read_text(encoding="utf-8")
        for part in ("html", "css", "js")
    }
    web = st.components.v2.component("topic_web", **parts)
    # on_ask_change ger resultatet fältet ask, värdet som knappen skickade
    return web(data=load_web(), key="topic_web", on_ask_change=lambda: None).ask
