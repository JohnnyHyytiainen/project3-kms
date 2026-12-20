# Retrieval

Finds the chunks that answer a question. `search()` embeds the question with the same model as the corpus, asks ChromaDB for the nearest vectors and looks up their chunk rows in Postgres. `rerank()` merges chunks with identical text and lets Grunden.ai's reranker put the candidates in a new order. A search can be limited to one or more courses. `GET /search` uses the search alone. `POST /ask` and both evaluation scripts use both.

## Files

| File | Contents |
|---|---|
| `src/kms/retrieval/search.py` | `SearchHit`, the shape of one hit, `build_course_filter()` and `search()` |
| `src/kms/retrieval/rerank.py` | `RERANK_CANDIDATES` (32), `get_rerank_client()`, `SourceCopy`, `RerankedHit`, `collapse_duplicate_texts()` and `rerank()` |

## One question, in order

```
question
  -> embed_texts() with bge-m3, the same function that embedded the corpus
  -> ChromaDB: the nearest vector_ids and their cosine distance, within the chosen courses
  -> Postgres: the chunk rows for those ids, kept in ChromaDB's order
  -> one SearchHit per chunk                          GET /search returns here
  -> chunks with identical text merged, copies kept   POST /ask continues
  -> bge-reranker-v2-m3 scores every candidate in one call
  -> RerankedHit list, highest score first, ranks from 1
```

`/ask` asks ChromaDB for 32 candidates, as many as Grunden.ai takes in one rerank call, and keeps the first `k` after reranking.

## What a hit holds

| Field | Value |
|---|---|
| `rank` | Position in the list, 1 is the best |
| `distance` | Cosine distance from ChromaDB. Lower is closer |
| `text` | The chunk's text from Postgres |
| `document_id`, `chunk_index` | Which document and which position in it |
| `filename`, `source_type` | The file name and `pdf`, `markdown` or `transcript` |
| `courses` | Every course the content belongs to |
| `source_location` | Page, heading and lines, or timestamp. See [extraction](extraction.md#sections-per-source-type) |
| `copies` | Only on `RerankedHit`: other documents with the same text, each with its id, file name and courses |

## Reads and writes

| | |
|---|---|
| **Reads** | ChromaDB `kms_chunks` (ids and distances), and `chunks`, `documents`, `source_files` and `courses` in Postgres |
| **Calls** | Grunden.ai: one embedding of the question, and one rerank call in `/ask` |
| **Writes** | Nothing |

## Errors

| Situation | Result |
|---|---|
| A vector in ChromaDB has no chunk row in Postgres | `RuntimeError`: the index is out of sync, run the reconciliation |
| The rerank call answers 429 | Up to 5 attempts, waiting as long as the `Retry-After` header says |
| Any other error from the rerank call | `httpx2.HTTPStatusError` |
| More than 32 unique texts to rerank | `ValueError` |

## How it runs

Retrieval has no command of its own. It runs inside the API, the retrieval harness and the answer evaluation, see [commands.md](../commands.md).

## Decisions worth knowing

- **ChromaDB gives the order, Postgres gives the content.** File name, courses and location exist only in Postgres, the source of truth.
- **The course filter sits inside the ChromaDB query.** Every chunk carries its courses as a list in ChromaDB's metadata. `build_course_filter()` matches one course with `$contains` and several courses through `$or`, so the `k` nearest are chosen among the chosen courses' chunks. Without courses there is no filter, and the evaluation scripts send the same query as before.
- **The question is embedded with the same function and model as the corpus.** Questions and chunks must sit on the same map for the distance to mean anything.
- **Identical texts are merged before reranking.** The same README chunk can exist in six courses and would otherwise fill the top of the list. The other documents follow as copies, so their courses stay visible. Search engines call this collapsing.
- **One rerank call per question.** The number of candidates is Grunden.ai's limit per call, so reranking adds one call to `/ask`.
- **The reranker's score sets the order and nothing else.** Measured on the dev set, the score did not separate questions with an answer in the corpus from questions without one, so no threshold is built on it.
