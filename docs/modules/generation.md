# Generation

Writes the answer. `build_prompt()` numbers the sources by their rank, with file name and source type, and adds the question. The PydanticAI agent sends the instructions and the prompt to the answer model once and returns the answer as plain text, with each claim cited as `[1]`, `[2]` and so on. The same model also writes the quizzes, through an agent of its own.

## Files

| File | Contents |
|---|---|
| `src/kms/generation/agent_instructions.py` | `ANSWER_INSTRUCTIONS`, the instructions in version 6, and `build_prompt()` |
| `src/kms/generation/agent.py` | `build_answer_model()`, the agent `answer_agent` and `generate_answer()` |
| `src/kms/generation/quiz_instructions.py` | `QUIZ_INSTRUCTIONS`, the quiz instructions in version 2, and `build_quiz_prompt()` |
| `src/kms/generation/quiz.py` | `QuizQuestion` and `Quiz`, the shape of the answer, the agent `quiz_agent` and `generate_quiz()` |
| `docs/prompts/answer_instructions_prompts.md` | Every version of the answer instructions, 1 to 6 |
| `docs/prompts/quiz_instructions_prompts.md` | Every version of the quiz instructions, 1 and 2 |

## The prompt

```
Sources:

[1] slides_GDPR.pdf (pdf)
<the chunk's text>

[2] A1_gdpr-basics-the-7-core-principles-personal-data-fines-intro-rc2c8F51CvM.md (transcript)
<the chunk's text>

Question: Vilka sju principer bygger GDPR på?
```

The number of a source is the hit's rank, so `[2]` in the answer points at the second source in the response from `/ask`.

## What the instructions ask for

- The answer is written in the language of the question, also when every source is in another language.
- Only the numbered sources are used, with no added definitions, examples or terms.
- A transcript is speech converted to text. Its words never appear as code, and a misheard word is never corrected.
- Text is formatted as code only when it appears exactly like that in a pdf or markdown source.
- When the sources answer part of the question, the answer gives that part and says which part is not covered.
- When the sources do not answer the question, the answer says so and points to related material in the sources.
- Every source used is cited with its number.

## The answer model

Three settings in `.env` name the model by its role: `ANSWER_BASE_URL`, `ANSWER_API_KEY` and `ANSWER_MODEL`. Any provider with an OpenAI-compatible chat API works. The current model is `deepseek-v4.1-flash-1214` at Grunden.ai. No temperature is set: Grunden.ai accepts the parameter, and measured answers varied as much at 0 as at 1.

## The quiz

`generate_quiz()` sends the numbered sources, the number of questions, the language and the topic to `quiz_agent` and gets a list of `QuizQuestion` back: the question, the correct answer, exactly three wrong answers, an explanation and the number of the source.

The shape is sent with the call as a JSON schema (`NativeOutput`), and the answer is checked in three steps:

| Check | Result |
|---|---|
| A field is missing, or the number of wrong answers is not three | The error goes back to the model, which gets one more attempt |
| `check_options()`: the correct answer is a single letter, or two options have the same text | The same |
| The question points at a source number outside the list | The question is left out |

What the quiz instructions ask for:

- Each question tests one concept that its source explains, and only the numbered sources are used.
- The student never sees the sources, so a question holds every value it needs and never refers to a source.
- The wrong answers are plausible and about as long as the correct one.
- A question is never built on the exact wording of a command, name or number that only appears in a transcript.
- Fewer questions are written when the sources do not support more.

## Reads and writes

| | |
|---|---|
| **Reads** | The question and the hits from [retrieval](retrieval.md) |
| **Calls** | The answer model: once per question to `/ask`, once or twice per quiz |
| **Writes** | Nothing |

## Decisions worth knowing

- **The instructions are versioned in code with git.** Each version is kept in `docs/prompts/`, and the answer baselines in `eval/baselines/` from 2026-12-17 on carry the version in their file name, such as `_v6`.
- **The source type stands in each source's header.** The model can only follow a rule about transcripts if it can see which sources are transcripts.
- **Imports go one way.** `agent.py` imports `agent_instructions.py`, in that direction only, so the instructions and the prompt can be tested with no model.
- **The agent is created once, when the module is imported.** Tests replace its model with `answer_agent.override(model=TestModel())`, and `tests/unit/conftest.py` blocks every real model call.
- **The quiz has its own agent and instructions.** `/ask` and every measurement made on it stay the same when the quiz changes.
- **The correct answer is written out in full.** The page corrects an answer by comparing the chosen option with `correct_answer`, so both hold the same text.
- **The quiz is checked by reading questions.** It has no eval set.

## Known limitations

- **The model often writes the correct answer as a letter in its first attempt.** `check_options()` refuses it and the second attempt holds full texts, which roughly doubles the waiting time. Seen on 2026-12-22 in 7 of 8 quizzes with ten questions, and all of them had ten questions after the second attempt.
