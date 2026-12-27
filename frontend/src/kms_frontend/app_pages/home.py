# home.py - första sidan
# Kod: Engelska
# Kommentarer: Svenska

"""The first page: the logo in the middle of the web of courses and topics."""

import streamlit as st

from kms_frontend.topic_web import show_topic_web

# Nätet fyller hela fönstret, de andra vyerna behåller sin bredd
st.set_page_config(layout="wide")
st.html("<style>.stMainBlockContainer {padding: 3.75rem 0 0; max-width: none;}</style>")

# ===== Knappen i nätet: valet sparas och frågevyn öppnas =====
if choice := show_topic_web():
    topic = choice["topic"]
    st.session_state.web_choice = {
        # Utan ämne öppnas frågevyn med kurserna valda och en tom ruta
        "question": f"Explain the basics of {topic}." if topic else None,
        "courses": choice["courses"],
    }
    st.switch_page("app_pages/ask.py")
