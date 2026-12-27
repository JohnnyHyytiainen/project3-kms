# app.py
# Kod: Engelska
# Kommentarer: Svenska


"""
The frame of the page.
Builds client, draws the menu with the views in the header and runs the chosen view.

Started from frontend/ with: uv run streamlit run src/kms_frontend/app.py
"""

import streamlit as st

from kms_frontend.cache import get_client

# ===== 1: Klienten hämtas överst i varje run, något fel i .env syns på varje vy DIREKT ====
get_client()

# ===== 2: En sida per vy, Path utgår från folder som app.py ligger i =====
pages = [
    st.Page("app_pages/home.py", title="Omni-Schola", default=True),
    st.Page("app_pages/ask.py", title="Ask questions to your data"),
    st.Page("app_pages/quiz.py", title="Quiz"),
    st.Page("app_pages/exam.py", title="Exam"),
]

# ===== 3: Meny står i sidhuvudet, sidomenyn bär bara vyns settings =====
st.navigation(pages, position="top").run()
