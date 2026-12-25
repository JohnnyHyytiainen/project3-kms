# Evaluation

Two scripts measure the system against question sets checked by hand. The retrieval harness measures whether the right documents come up for each question. The answer evaluation runs every question the same way as `POST /ask` and prints the answers for grading. Every change to retrieval or answers was measured on the dev set before it was kept.

## Files

| File | Contents |
|---|---|
| `src/kms/evaluation/harness.py` | `EvaluationPair`, `load_pairs()`, `split_by_answer()`, `expected_documents()`, `first_hit_rank()`, the summaries and `run_eval()` |
| `src/kms/evaluation/answers_evaluation.py` | `format_answer()` and `run_answers()`. Reuses the loading and splitting from the harness |
| `eval/dev.jsonl`, `eval/control.jsonl`, `eval/test.jsonl` | The question sets |
| `eval/baselines/` | One dated file per measurement that was kept |
| `eval/archive/` | The inputs the test set was drawn from |
| `tools/draw_eval_split.py` | Drew the test set once, per course and with a fixed seed. Refuses a second run |

## The question sets

One question per line:

```json
{"id": "q001", "question": "Vad är en uppdateringsanomali i en databastabell?", "expected_sources": ["data_modeling_course/07_normalization/slides_normalization.pdf", "youtube_transcripts/COMPLETE_COURSE_TRANSCRIPTS/data_modeling_course_DONE/07_normalization/07_part_1_normalisation-in-data-modeling-rdbms-GLHNqVYufsw.md"]}
```

`expected_sources` lists every file that answers the question, as `source_path`. An empty list marks a question written to have no answer in the corpus.

| Set | Questions | Use |
|---|---|---|
| `dev.jsonl` | 75 with an answer, 10 without | Every measurement during development |
| `control.jsonl` | 15, one per course, all with an answer | Every question must stay at rank 1 in ChromaDB's order. A drop means the index or the search is broken |
| `test.jsonl` | 45 with an answer, 5 without | Read at the final measurement. Read twice on 2026-12-25, before and after the OCR step took pages with their content in an image. The change came from a question in the dev set |

## Retrieval harness

For each question with an answer, the harness runs `search()` once with 32 candidates and compares two orders of the same hits with the expected documents:

| Order | Is | 
|---|---|
| `chroma` | The first 10 hits in ChromaDB's order, the order `/search` returns |
| `reranked` | The first 10 hits after `rerank()`, the order `/ask` sends to the answer model |

| Measure | Means |
|---|---|
| Hit rate@k, for k 1, 3, 5 and 10 | The share of questions with at least one expected document in the top k |
| MRR | The mean of 1 / rank of the first expected document, 0 when none comes up |

Both are counted on documents, and k counts chunks, so one document can take several places in the top k. A reranked hit counts for its own document and for every document it carries as a copy. The time of each rerank call is summarized after the measures, and the questions without an answer are listed at the end.

## Answer evaluation

Each question goes through `search()` with 32 candidates, `rerank()`, the first 5 hits and `generate_answer()`, the same path as `/ask`. The script prints one block per question with the sources the model got and its answer. The answers are graded with the labels from CRAG (Meta, 2024):

| Label | Meaning |
|---|---|
| Grounded | Yes or no: every claim in the answer is supported by its sources |
| `perfect` | Answers the question, nothing made up |
| `acceptable` | A useful answer with something missing |
| `missing` | Says the sources are missing and answers nothing |
| `incorrect` | A wrong or made-up answer |
| Rejected | For questions without an answer: yes when the answer says the sources are missing, no when it presents something as the answer |

An LLM grades the whole file, and runs that are compared are graded by the same LLM in the same pass. The answer texts stay in the gitignored `scratch/`; the repository gets one line per question.

## Baselines

| File | Measures |
|---|---|
| `2026-11-08_dev.txt`, `2026-11-08_holdout.txt` | Retrieval, first baseline on the first dev set and the hold-out set |
| `2026-11-12_dev_after_cleaning.txt` | Retrieval after text cleaning |
| `2026-11-22_dev_answers.txt` | Answers, first baseline, with the earlier GLM model |
| `2026-12-16_dev_after_linux.txt` | Retrieval after the last course was added and the corpus was locked |
| `2026-12-17_dev_after_split.txt` | Retrieval on the dev set after the split into dev, control and test |
| `2026-12-17_dev_answers_v1.txt`, `2026-12-17_dev_answers_v6.txt` | Answers with instructions version 1 and 6 |
| `2026-12-19_dev_reranked.txt`, `2026-12-19_dev_answers_v6_rerank.txt` | Retrieval in both orders, and answers, with reranking |
| `2026-12-19_dev_reranked_ocr.txt`, `2026-12-19_dev_answers_v6_rerank_ocr.txt` | The same after OCR |
| `2026-12-25_dev_reranked.txt`, `2026-12-25_test_reranked.txt`, `2026-12-25_dev_answers.txt`, `2026-12-25_test_answers.txt` | The final measurement, before the change to the OCR step |
| `2026-12-25_control_ocr_images.txt`, `2026-12-25_dev_reranked_ocr_images.txt`, `2026-12-25_test_reranked_ocr_images.txt`, `2026-12-25_dev_answers_ocr_images.txt`, `2026-12-25_test_answers_ocr_images.txt` | The same after the OCR step took pages with their content in an image. **The current baselines** |

A retrieval line reads `q001 chroma  2 reranked  1 <question>`: the rank of the first expected document in each order. An answer line reads `q001 reached yes  1  grounded yes  perfect  <question>`: whether an expected document reached the model and at which rank, then the grading.

## How it runs

The commands are in [commands.md](../commands.md#7-evaluation). Both scripts call Grunden.ai and run from the repository root.

## Decisions worth knowing

- **Measure first, change next.** The harness and its baseline existed before any change to retrieval, so every change has a measured before and after.
- **The harness calls `search()` directly.** It runs in the same process as the code it measures, with no server in between.
- **Measures count documents.** A question asks for knowledge, and any chunk of a document that answers it counts.
- **One search per question with the largest k.** The smaller k are counted from the same list, so all measures describe the same hits.
- **A question that moves between runs is read on the documents that took its place.** A single question weighs 1.3 points on the dev set, so one moved question is noise until the documents explain it.
