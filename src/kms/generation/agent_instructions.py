# agent_instructions.py
# Vad agenten får veta: instruktionen och prompten
# Kod: Engelska
# Kommentarer: Svenska

# Importerar ALDRIG agent.py. Pilen går bara åt ett håll: agent.py -> den här filen
from kms.retrieval.search import SearchHit

# ===== 1: Instruktionerna(prompten) =====
# Version 2, 2026-12-17. Version 1 ligger i docs/prompts/...
ANSWER_INSTRUCTIONS = (
    "Answer in the same language as the question. "
    "Use only the numbered sources in the prompt, never your own knowledge. "
    "Give a complete answer: combine what the relevant sources say, explain it, "
    "and include code examples from the sources when they help. "
    "Use lists or short headings when the answer has several parts. "
    "If the sources answer only part of the question, give that part "
    "and say what the sources do not cover. "
    "If the sources do not answer the question, say that the sources are missing "
    "and point to related material in the sources that may help. "
    "Cite each source you use with its number in brackets, like [1]."
)


# ===== 2: Prompten ur träffarna =====
def build_prompt(question: str, hits: list[SearchHit]) -> str:
    """
    Builds the prompt from the numbered hits and the question.
    The number of each source is the hit's rank, so [2] in the answer
    points at the hit with rank 2.
    """
    sources = "\n\n".join(f"[{hit.rank}] {hit.filename}\n{hit.text}" for hit in hits)
    return f"Sources:\n\n{sources}\n\nQuestion: {question}"
