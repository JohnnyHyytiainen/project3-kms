# Evaluation results

Ten measurements of the same system, from the first search in November to the final measurement in December 2026. This page shows the result of each one, what changed before it and which results can be compared.

How a measurement is made, what the labels mean and how to read a line in a file is in [docs/modules/evaluation.md](../docs/modules/evaluation.md).

**[Measurement 10](baselines/10_2026-12-25_final_ocr_image_pages) describes the system as it is today.**

## What can be compared

| Number | Set by | Compare it |
|---|---|---|
| Hit rate@5 and MRR | Code | Between measurements on the same questions: 1, 2 and 4, and the development set in 5 to 10 |
| Answer score, from -1 to 1 | A grader who reads every answer | Within one table below. The questions or the grader change between the tables |

A small difference in the answer score is variation. In measurements 9 and 10, questions with identical sources moved the score by 0.03, up in one set and down in the other.

## Thirty questions, graded by hand

| # | Date | What changed | Hit rate@5 | MRR | Answer score |
|---|---|---|---|---|---|
| [1](baselines/01_2026-11-08_first_baseline) | 2026-11-08 | The first measurement of the search | 0.90 | 0.74 | |
| [2](baselines/02_2026-11-12_text_cleaning) | 2026-11-12 | Text cleaning in the extraction | 0.87 | 0.76 | |
| [3](baselines/03_2026-11-22_first_answers) | 2026-11-22 | The first answers, with the earlier GLM model | | | 0.83 |
| [4](baselines/04_2026-12-16_two_new_courses) | 2026-12-16 | The courses in AIOps and Linux added, and the corpus locked | 0.90 | 0.77 | |

Measurement 1 also holds a separate hold-out set of ten questions, with hit rate@5 0.90 and MRR 0.79.

## Seventy-five questions, graded by Claude Opus 5.5

| # | Date | What changed | Hit rate@5 | MRR | Answer score |
|---|---|---|---|---|---|
| [5](baselines/05_2026-12-17_new_questions) | 2026-12-17 | New question sets and a new answer model, with answer instructions version 1 | 0.93 | 0.82 | 0.77 |
| [6](baselines/06_2026-12-17_prompt_v6) | 2026-12-17 | Answer instructions version 6 | as 5 | as 5 | 0.75 |
| [7](baselines/07_2026-12-19_reranking) | 2026-12-19 | Reranking | 0.89 | 0.82 | 0.83 |
| [8](baselines/08_2026-12-19_ocr_empty_pages) | 2026-12-19 | OCR of pdf pages with no text | 0.91 | 0.83 | 0.83 |

- **Version 6 stayed with a score 0.02 lower.** It answers in the language of the question and takes code only from pdf and markdown sources, and the score measures neither.
- **From measurement 7 on, hit rate and MRR are read after reranking,** the order the answer model gets. Hit rate@5 went down and the answers got better, and the decision was made on the answers.

## The final measurement, graded by Claude Opus 5.6

| # | Date | What changed | Set | Hit rate@5 | MRR | Answer score |
|---|---|---|---|---|---|---|
| [9](baselines/09_2026-12-25_final_first_run) | 2026-12-25 | Nothing since 8. The first reading of the test set | Development | 0.91 | 0.83 | 0.79 |
| | | | Test | 0.89 | 0.79 | 0.87 |
| [10](baselines/10_2026-12-25_final_ocr_image_pages) | 2026-12-25 | OCR also of pdf pages with a short text next to a large image | Development | 0.93 | 0.84 | 0.85 |
| | | | Test | 0.89 | 0.78 | 0.82 |

Every question written to have no answer in the material was declined, in all measurements from 5 on: 10 of 10 in the development set and 5 of 5 in the test set. The control set kept all 15 questions at rank 1 in ChromaDB's order in measurements 7, 8 and 10.

## Files

Each measurement has a folder in `baselines/` with its number, date and what changed. The files have the same names in every folder:

| File | Holds |
|---|---|
| `dev_retrieval.txt` | The rank of the right document for every question, and the summary |
| `dev_answers.txt` | The grading of every answer, and the summary |
| `test_retrieval.txt`, `test_answers.txt` | The same for the test set |
| `control_retrieval.txt`, `holdout_retrieval.txt` | The rank for every question in the control set and the hold-out set |

The question sets are `dev.jsonl`, `test.jsonl` and `control.jsonl` in this folder. `archive/` holds the questions the test set was drawn from.

A new measurement gets the next number, a folder in `baselines/` and a row on this page.
