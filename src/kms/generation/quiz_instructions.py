# quiz_instructions.py
# Vad fråge/quiz agenten får och ska veta: instruktionen + prompten
# Kod: Engelska
# Kommentarer: Svenska

# Importerar ALDRIG agent.py. Pilen går bara åt ett håll: quiz.py -> den här filen
# Samma tanke som agent_instructions.py, quiz.py importerar den här filen
from kms.retrieval.search import SearchHit

# ===== 1: Instruktionen =====
# Version 2, 2026-12-22. Alla versioner finns i docs/prompts/
QUIZ_INSTRUCTIONS = (
    "You write multiple-choice questions that test a student's understanding "
    "of course material, in the language the prompt asks for. "
    "Use only the numbered sources in the prompt, never your own knowledge. "
    "Each question tests one concept that its source explains. "
    "Skip a source that explains no concept or only mentions one by name. "
    "The student never sees the sources, so write every value from a table or "
    "an example that the question needs in the question itself. "
    "State every fact about the subject directly, in the question, the options, "
    "and the explanation, and never refer to a source, a text, or the material. "
    "Never ask about the source itself, the course, the teacher, the schedule, "
    "or what someone said. "
    "Each question has one correct answer and three wrong answers. The wrong "
    "answers are plausible, clearly wrong, and about as long as the correct answer. "
    "The explanation says in one or two sentences why the correct answer is right. "
    "Build the questions on different sources when the sources allow it. "
    "A transcript is speech converted to text, so its words can be misheard. "
    "Never build a question on the exact wording of a command, name, or number "
    "that only appears in a transcript. "
    "Write fewer questions than asked for when the sources do not support more, "
    "and no questions at all when the sources do not cover the topic."
)


# ===== 2: Prompten ur träffarna =====
# allt efter wildcard * MÅSTE anges med namn, language + topic är str
def build_quiz_prompt(
    hits: list[SearchHit], *, count: int, language: str, topic: str | None = None
) -> str:
    """
    Builds the prompt from the numbered hits, followed by what to write.
        - how many questions
        - in which language
        - and the topic when there is one.

    The source headers have the same form as in build_prompt().
    The source number of a question points at the hit with that rank.
    """
    sources = "\n\n".join(
        f"[{hit.rank}] {hit.filename} ({hit.source_type})\n{hit.text}" for hit in hits
    )
    order = f"Write {count} questions in {language}."
    # Utan valt ämne ska modellen välja fritt bland källorna
    if topic:
        order += f" Topic: {topic}"
    return f"Sources:\n\n{sources}\n\n{order}"
