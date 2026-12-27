# ask.py - frågesidan
# Kod: Engelska
# Kommentarer: Svenska

"""
The question view.

The user limits the search to courses in the sidebar and asks in the chat box.
The questions and answers of the visit are shown as a message history.
The button in the web on the first page opens the view with a question and courses.
"""

import streamlit as st

from kms_frontend.api_client import ApiError, ask
from kms_frontend.cache import get_client, load_courses
from kms_frontend.components import course_picker, source_card

# Konstant för källor per fråga, samma standard som k i API's AskRequest
NUM_SOURCES = 5

# Historikens höjd i pixlar, 500px för att vara "mobilvänligt"
HISTORY_HEIGHT = 500


# --- 1: Ett meddelande från historiken ritas i sitt eget fält ---
def show_message(message: dict) -> None:
    """
    Writes one message from the history:
    a question as its text,
    an answer as its text with one source card per source,
    a failed answer as the error.
    """
    with st.chat_message(message["role"]):
        # Misslyckat svar har bara sitt felmeddelande som output
        if "error" in message:
            st.error(message["error"])
            return
        st.markdown(message["content"])
        # En fråga har inga källor, get() ger då en tom lista
        sources = message.get("sources", [])
        if sources:
            # Alla källor under en rubrik, varje källa med sitt eget kort
            with st.expander("Sources"):
                for source in sources:
                    source_card(source)


# ===== 2: CLIENT ur cachen, samma klient som alla sidor delar på =====
client = get_client()


# Valet från nätet på första sidan, pop() gör att det används en gång
web_choice = st.session_state.pop("web_choice", None)


# ===== 3: Kurserna i sidopanelen =====
# Utan kurslista söks det på alla kurser
with st.sidebar:
    try:
        course_list = load_courses(client)
    except ApiError as exc:
        st.error(str(exc))
        course_list = []
    if web_choice:
        # Rutan tar bort en kurs som inte finns i listan
        st.session_state.courses = web_choice["courses"]
    # Tom lista == inget filter i API't, samma sökning som utan kursval
    courses = course_picker(course_list)


# ===== 4: Historiken bor i session_state och ritas/skrivs om vid varje NY körning =====
if "messages" not in st.session_state:
    st.session_state.messages = []

# En ruta med fast höjd, som scrollar ned till det senaste meddelandet av sig själv
history = st.container(height=HISTORY_HEIGHT, autoscroll=True)
with history:
    for message in st.session_state.messages:
        show_message(message)


# ===== 5: Körs bara där en fråga skickades =====
question = st.chat_input("Ask a question about the course material.")
if web_choice:
    question = web_choice["question"]
if question:
    with history:
        # Frågan ska sparas och ritas/skrivas direkt, innan API't ens svarar
        question_message = {"role": "user", "content": question}
        st.session_state.messages.append(question_message)
        show_message(question_message)

        try:
            with st.spinner("Searching the material..."):
                result = ask(client, question, k=NUM_SOURCES, courses=courses)
        except ApiError as exc:
            # Felet ska sparas som ett svar, historiken ska visa det som användaren såg
            answer_message = {"role": "assistant", "error": str(exc)}
        else:
            answer_message = {
                "role": "assistant",
                "content": result["answer"],
                "sources": result["sources"],
            }
        st.session_state.messages.append(answer_message)
        show_message(answer_message)
