# Answer instructions, version 2

**ACTIVE**. Used with `deepseek-v4.1-flash-1214` in the answer baseline of 2026-12-17, and in the second
dev run with `deepseek-v4.1-flash-1214` on 2026-12-17. The first run with `deepseek-v4.1-flash-1214` and version 1 gave too short and strict answers, this led to to version 2 which is active in `src/kms/generation/agent_instructions.py`.

```python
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
```