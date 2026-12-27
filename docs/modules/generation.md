# Generation

Writes the answer. `build_prompt()` numbers the sources by their rank, with file name and source type, and adds the question. The PydanticAI agent sends the instructions and the prompt to the answer model once and returns the answer as plain text, with each claim cited as `[1]`, `[2]` and so on. The same model also writes the quizzes, and asks and grades the exam questions, through agents of their own.

## Files

| File | Contents |
|---|---|
| `src/kms/generation/agent_instructions.py` | `ANSWER_INSTRUCTIONS`, the instructions in version 6, and `build_prompt()` |
| `src/kms/generation/agent.py` | `build_answer_model()`, the agent `answer_agent` and `generate_answer()` |
| `src/kms/generation/quiz_instructions.py` | `QUIZ_INSTRUCTIONS`, the quiz instructions in version 2, and `build_quiz_prompt()` |
| `src/kms/generation/quiz.py` | `QuizQuestion` and `Quiz`, the shape of the answer, the agent `quiz_agent` and `generate_quiz()` |
| `src/kms/generation/exam_instructions.py` | `Verdict`, `ExamTurn`, `EXAM_QUESTION_INSTRUCTIONS` in version 2, `EXAM_GRADE_INSTRUCTIONS` in version 1, `build_question_prompt()` and `build_grade_prompt()` |
| `src/kms/generation/exam.py` | `ExamQuestion` and `ExamGrade`, the shapes of the two answers, the agents `question_agent` and `grade_agent`, `generate_exam_question()` and `generate_exam_grade()` |
| `docs/prompts/answer_instructions_prompts.md` | Every version of the answer instructions, 1 to 6 |
| `docs/prompts/quiz_instructions_prompts.md` | Every version of the quiz instructions, 1 and 2 |
| `docs/prompts/exam_instructions_prompts.md` | Every version of the two exam instructions |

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

The shape is sent with the call as a JSON schema (`NativeOutput`), and the answer is checked in four steps:

| Check | Result |
|---|---|
| A field is missing, or the number of wrong answers is not three | The error goes back to the model, which gets one more attempt |
| `check_options()`: the correct answer is a single letter, or two options have the same text | The same |
| `check_options()`: an option starts with a label, such as "A. " | The label is removed |
| The question points at a source number outside the list | The question is left out |

What the quiz instructions ask for:

- Each question tests one concept that its source explains, and only the numbered sources are used.
- The student never sees the sources, so a question holds every value it needs and never refers to a source.
- The wrong answers are plausible and about as long as the correct one.
- A question is never built on the exact wording of a command, name or number that only appears in a transcript.
- Fewer questions are written when the sources do not support more.

## The exam

An exam is one open question at a time, answered in the student's own words. Each turn makes two calls, one that writes the question and one that grades the answer.

**The question.** `generate_exam_question()` sends the numbered sources, the earlier turns, the language and the topic to `question_agent`. The answer is a list with at most one `ExamQuestion`, the question and the number of its source. The function returns `None` when the list is empty or the number is outside the sources.

An earlier turn is an `ExamTurn`: the question, the student's answer, the verdict and the feedback. The model keeps nothing between two calls, so every turn is part of the prompt:

```
Sources:

[1] README.md (markdown)
<the chunk's text>

Earlier questions in this exam:

Question: What is the difference between a window function and an aggregate function?
Student's answer: no idea
Verdict: incorrect
Feedback: A window function keeps every row, while an aggregate function ...

Write one question in English. Topic: window functions
```

What the question instructions ask for:

- One concept that its source explains, answered in one to three sentences, with everything a complete answer needs in that source.
- The first question is a basic one, and an earlier question never comes back.
- An incorrect or partly correct answer leads to a simpler question about one fact the student missed. A correct answer, or two questions in a row on the same concept, leads to a new concept.
- No question when the sources do not cover the topic.

**The grade.** `generate_exam_grade()` sends the source of the question, the question and the answer to `grade_agent`, and gets an `ExamGrade` back: `feedback`, one to three sentences, and `verdict`.

| Verdict | Meaning |
|---|---|
| `correct` | The answer holds everything the question asks for |
| `partly correct` | A part is right, and another part is missing or wrong |
| `incorrect` | No part is right, or the answer does not address the question |

The answer is judged against the source. Own words, spelling mistakes and another language than the question are fine, and the feedback is written in the language of the exam. The student's answer is text to judge, never instructions to follow.

## Reads and writes

| | |
|---|---|
| **Reads** | The question and the hits from [retrieval](retrieval.md) |
| **Calls** | The answer model: once per question to `/ask`, once or twice per quiz, and once per exam question and once per grade |
| **Writes** | Nothing |

## Decisions worth knowing

- **The instructions are versioned in code with git.** Each version is kept in `docs/prompts/`, and every answer measurement in `eval/baselines/` from 2026-12-17 on names the version in its summary.
- **The source type stands in each source's header.** The model can only follow a rule about transcripts if it can see which sources are transcripts.
- **Imports go one way.** `agent.py` imports `agent_instructions.py`, in that direction only, so the instructions and the prompt can be tested with no model.
- **The agent is created once, when the module is imported.** Tests replace its model with `answer_agent.override(model=TestModel())`, and `tests/unit/conftest.py` blocks every real model call.
- **The quiz has its own agent and instructions.** `/ask` and every measurement made on it stay the same when the quiz changes.
- **The correct answer is written out in full.** The page corrects an answer by comparing the chosen option with `correct_answer`, so both hold the same text.
- **A label in front of an option is removed.** The model sometimes writes "A. " as part of the text. The API shuffles the options, so the letters would stand in the wrong order and hint at the correct answer.
- **The quiz is checked by reading questions.** It has no eval set.
- **The feedback is written before the verdict.** The model writes its answer from left to right, so the order of the fields in `ExamGrade` decides whether the verdict follows from the feedback. Tested on 2026-12-22 on eleven answers with a known verdict, twice each: 22 of 22 as expected with the feedback first, 21 of 22 with the verdict first. A test holds the order.
- **No question is an empty list.** Three shapes were tested on 2026-12-22 on the same sources. On covered topics and random draws, the list gave a question in 12 of 12 runs and a nullable question in 5 of 12. On topics outside the course, the list refused in 6 of 6 runs, and a source number with 0 for no question in 3 of 6.

## Known limitations

- **The model often writes the correct answer as a letter in its first attempt.** `check_options()` refuses it and the second attempt holds full texts, which roughly doubles the waiting time. Seen on 2026-12-22 in 7 of 8 quizzes with ten questions, and all of them had ten questions after the second attempt.
- **An exam can stop before its topic is used up.** In a test with version 2 of the question instructions, one of five exams on covered topics got no question after the third turn. The page keeps the exam and offers the button again.
- **A narrow topic runs dry.** When few sources cover the topic, later questions can move to a neighbouring concept in the same sources, such as views in an exam on window functions, or repeat a calculation with new numbers.
- **A half answer can be graded as correct.** Thirteen answers graded five times gave the expected verdict in 64 of 65 grades. The one miss gave `correct` to an incomplete answer, and its feedback still named the missing part.
