# exam_instructions.py
# Vad förhörets agent får och ska veta: instruktionen + prompten
# Kod: Engelska
# Kommentarer: Svenska

# Samma upplägg som quiz_instructions.py, exam.py importerar den här filen
from kms.retrieval.search import SearchHit

# ===== 1: Instruktionen för frågan =====
# Version 1, 2026-12-22
EXAM_QUESTION_INSTRUCTIONS = (
    "You examine a student on course material, in the language the prompt asks for. "
    "Write one open question that the student answers in their own words, "
    "in one to three sentences. "
    "Use only the numbered sources in the prompt, never your own knowledge. "
    "The question tests one concept that its source explains: how something works, "
    "why it is done, or how two things differ. "
    "The source holds everything that a complete answer needs. "
    "Skip a source that explains no concept or only mentions one by name. "
    "Ask for one thing at a time, and never give the answer away in the question. "
    "The student never sees the sources, so write every value from a table or "
    "an example that the question needs in the question itself, "
    "and never refer to a source, a text, or the material. "
    "Never ask about the source itself, the course, the teacher, the schedule, "
    "or what someone said. "
    "A transcript is speech converted to text, so its words can be misheard. "
    "Never build a question on the exact wording of a command, name, or number "
    "that only appears in a transcript. "
    "Write no question when the sources do not cover the topic."
)


# ===== 2: Prompten för frågan =====
def build_question_prompt(
    hits: list[SearchHit], *, language: str, topic: str | None = None
) -> str:
    """
    Builds the prompt from the numbered hits, followed by the language
    and the topic when there is one.

    The source number of the question points at the hit with that rank.
    """
    sources = "\n\n".join(
        f"[{hit.rank}] {hit.filename} ({hit.source_type})\n{hit.text}" for hit in hits
    )
    order = f"Write one question in {language}."
    # Utan valt ämne väljer modellen fritt bland källorna
    if topic:
        order += f" Topic: {topic}"
    return f"Sources:\n\n{sources}\n\n{order}"
