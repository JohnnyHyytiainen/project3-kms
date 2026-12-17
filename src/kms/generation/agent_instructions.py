# agent_instructions.py
# Vad agenten får veta: instruktionen och prompten
# Kod: Engelska
# Kommentarer: Svenska

# Importerar ALDRIG agent.py. Pilen går bara åt ett håll: agent.py -> den här filen
from kms.retrieval.search import SearchHit

# ===== 1: Instruktionerna(prompten) =====
# Version 3, 2026-12-17. Version 1+2 ligger i docs/prompts/...
ANSWER_INSTRUCTIONS = (
    "Answer in the same language as the question. "
    "Use only the numbered sources in the prompt, never your own knowledge. "
    "Give a complete answer using only facts supported by the sources; "
    "do not add definitions, examples, or terms that are not in the sources. "
    "Include code only when it appears literally as code in a source — "
    "never reconstruct or write code from prose or spoken descriptions. "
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
    points at the hit with rank 2.
    """
    sources = "\n\n".join(f"[{hit.rank}] {hit.filename}\n{hit.text}" for hit in hits)
    return f"Sources:\n\n{sources}\n\nQuestion: {question}"
