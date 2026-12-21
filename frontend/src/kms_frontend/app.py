# app.py - frågesidan
# Kod: Engelska
# Kommentarer: Svenska

"""
Question page for the KMS. Sends the question to POST /ask and shows the answer.
Started from frontend/ with: uv run streamlit run src/kms_frontend/app.py
"""

import streamlit as st

from kms_frontend.api_client import ApiError, ask
from kms_frontend.cache import get_client

# Antal källor per fråga, samma standard som k i API'ts AskRequest
NUM_SOURCES = 5


# === 1: Hämtas vid varje körning, så fel i .env syns när sidan laddas ===
client = get_client()
st.title("KMS")

# === 2: Formuläret skickar först när knappen trycks ===
with st.form("ask_form"):
    question = st.text_input("Question")
    submitted = st.form_submit_button("Ask")

# --- 3: Körs bara i körningen där knappen trycktes ---
if submitted:
    try:
        # Spinner syns så länge blocket väntar svar från API't
        with st.spinner("Searching the material"):
            result = ask(client, question, k=NUM_SOURCES)
    except ApiError as exc:
        # Meningen i ApiError är redan skriven för user i api_client
        st.error(str(exc))
    else:
        # Else körs endast när try går igenom u tan fel
        st.markdown(result["answer"])
        # Sources i samma ordning med samma nr som modellen fick
        st.subheader("Sources")
        for source in result["sources"]:
            # Rubrik: [rank] filnamn, samma [n] som output svaret
            with st.expander(f"[{source['rank']}] {source['filename']}"):
                # texten visas exakt som modellen fick utan markdown tolkning
                st.text(source["text"])
