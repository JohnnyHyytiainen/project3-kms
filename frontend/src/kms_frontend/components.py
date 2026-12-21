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


# --- 2: Platsen i filen som text ---
def format_location(source_type: str, location: dict | None) -> str:
    """
    The place in the file as a short text - the page for a pdf, the heading and
    lines for markdown, the time for a transcript.

    Empty when no place is known.
    """
    # Ingen plats sparad == inget att visa
    if not location:
        return ""
    if source_type == "pdf":
        return f"page {location['page']}"
    if source_type == "markdown":
        lines = f"lines {location['line_start']}-{location['line_end']}"
        # Text före filens första rubrik har heading None
        heading = location["heading"]
        return f"{heading}, {lines}" if heading else lines
    if source_type == "transcript":
        return f"at {location['timestamp']}"
    # En typ utan känd plats
    return ""


# --- 3: Källkortet ---
def source_card(source: dict) -> None:
    """
    One source as an expander, the title is the rank and the filename.
    Inside are the course, type, place and OCR mark, the text the model got,
    and the other documents with the same text.
    """
    location = source["source_location"]
    with st.expander(f"[{source['rank']}] {source['filename']}"):
        details = [
            ", ".join(source["courses"]),
            source["source_type"],
            format_location(source["source_type"], location),
        ]
        # En OCR sida är avskriven/läst och översatt av en bildmodell och KAN ha fel
        # Modellen har inte haft fel ÄN efter flertal runs men den KAN fortfarande ha fel
        if location and location.get("ocr"):
            details.append("OCR")
        # Tomma delar hoppas över exempelvis om det är en en plats som saknas
        st.caption(" · ".join(part for part in details if part))
        # st.text visar den exakta texten som modellen fick
        st.text(source["text"])
        # copies finns bara i svaren från /ask-endpoint
        for copy in source.get("copies", []):
            st.caption(
                f"Same text in {copy['filename']} ({', '.join(copy['courses'])})"
            )
