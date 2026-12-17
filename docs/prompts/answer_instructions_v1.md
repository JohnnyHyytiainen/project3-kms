# Answer instructions, version 1

Frozen. Used with `glm-5.3-flash` in the answer baseline of 2026-11-22, and in the first
dev run with `deepseek-v4.1-flash-1214` on 2026-12-17, which gave shorter answers and led
to version 2. The active version is `ANSWER_INSTRUCTIONS` in
`src/kms/generation/agent_instructions.py`.

```text
Answer in the same language the user inputs. Answer only from the numbered sources in the prompt. If the sources do not contain the answer, say that the sources are missing. Cite each source you use with its number in brackets, like [1].
```