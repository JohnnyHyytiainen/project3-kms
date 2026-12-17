# agent_instructions.py
# Vad agenten får veta: instruktionen och prompten
# Kod: Engelska
# Kommentarer: Svenska

# Importerar ALDRIG agent.py. Pilen går bara åt ett håll: agent.py -> den här filen
from kms.retrieval.search import SearchHit

# ===== 1: Instruktionerna(prompten) =====
# Version 6, 2026-12-17. Version 1 till 5 ligger i docs/prompts/
ANSWER_INSTRUCTIONS = (
    "Write the whole answer in the language of the question, "
    "even when all sources are in another language. "
    "Use only the numbered sources in the prompt, never your own knowledge. "
    "Give a complete answer using only facts supported by the sources; "
    "do not add definitions, examples, or terms that are not in the sources. "
    "Never state that a source contains, shows, or asks something it does not. "
    "Each source is marked with its type: pdf, markdown, or transcript. "
    "A transcript is speech converted to text, so its words can be misheard "
    "and it contains no code. Never put words from a transcript in backticks "
    "or code blocks, including command names, flags, file names, and table "
    "names, and never correct a misheard word with your own knowledge. "
    "Describe the commands a transcript mentions in words. "
    "Format text as code, in a code block or inline with backticks, only when "
    "it appears exactly like that in a pdf or markdown source. "
    "Use lists or short headings when the answer has several parts. "
    "If the sources answer only part of the question, give that part "
    "and state which part of the question is not covered, without naming "
    "missing commands, syntax, concepts, or products that do not appear "
    "in the sources or the question itself. "
    "If the sources do not answer the question, say that the sources are missing "
    "and point to related material in the sources that may help. "
    "Cite each source you use with its number in brackets, like [1]."
)


# ===== 2: Prompten ur träffarna =====
def build_prompt(question: str, hits: list[SearchHit]) -> str:
    """
    Builds the prompt from the numbered hits and the question.
    The number of each source is the hit's rank, so [2] in the answer
    points at the hit with rank 2. Each source header carries the hit's
    source type: pdf, markdown or transcript.

    """
    # Typen står i rubriken så att modellen ser vilka källor som är tal
    sources = "\n\n".join(
        f"[{hit.rank}] {hit.filename} ({hit.source_type})\n{hit.text}" for hit in hits
    )
    return f"Sources:\n\n{sources}\n\nQuestion: {question}"
