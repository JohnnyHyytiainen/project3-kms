# components.py, mina komponenter som flera sidor använder sig utav (tänk constants)
# Kod: Engelska
# Kommentarer: Svenska

"""
Shared parts of the page, each function draws one part with Streamlit.
Pages fetches the data through appi_client and passes it in.
"""

import streamlit as st


# --- 1: Kursväljaren ---
def course_picker(course_list: list[str]) -> list[str]:
    """
    Lets the user limit the search to ONE or MORE courses.
    Returns the chosen courses, an empty list searches every course.
    """
    # Inget val == alla kurser, rutan påpekar det med en placeholder
    return st.multiselect(
        "Courses",
        options=course_list,
        placeholder="All courses are selected as default",
    )
