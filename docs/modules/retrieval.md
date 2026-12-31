# Retrieval

Finds the chunks that answer a question. `search()` embeds the question with the same model as the corpus, asks ChromaDB for the nearest vectors and looks up their chunk rows in Postgres. `rerank()` merges chunks with identical text and lets Grunden.ai's reranker put the candidates in a new order. A search can be limited to one or more courses. `GET /search` uses the search alone. `POST /ask`, `POST /quiz` and `POST /exam/question` with a topic, and both evaluation scripts use both. A quiz or an exam without a topic has no text to search with, so `random_hits()` draws chunks at random. `get_source()` looks up the one chunk an exam answer is graded against.

## Files

| File | Contents |
|---|---|
| `src/kms/retrieval/search.py` | `SearchHit`, the shape of one hit, `build_course_filter()` and `search()` |
| `src/kms/retrieval/rerank.py` | `RERANK_CANDIDATES` (32), `get_rerank_client()`, `SourceCopy`, `RerankedHit`, `collapse_duplicate_texts()` and `rerank()` |
| `src/kms/retrieval/random_chunks.py` | `MIN_CHARS` (200) and `random_hits()` |
| `src/kms/retrieval/course_sources.py` | `TOPIC_SOURCES` (10), `RANDOM_SOURCES` (20) and `find_course_sources()`, the sources for a quiz or an exam |
| `src/kms/retrieval/source_chunk.py` | `get_source()` |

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

## The sources for a quiz or an exam

`find_course_sources()` takes a course and a topic, both optional:

- with a topic: `search()` for 32 candidates within the course, then `rerank()`, and the 10 best are kept
- without a topic: `random_hits()` draws 20 chunks

## Random chunks for a quiz or an exam

`random_hits()` draws up to `count` chunks straight from Postgres, in random order. A chunk is in the draw when:

- its document belongs to the chosen course, or to any course when none is chosen
- the source type is `pdf` or `markdown`
- the file name does not start with `exercise`
- none of the document's files is in a folder named `data`, where the labs keep their example data
- the text has at least 200 characters

## One source for a grade

`get_source()` finds a chunk by `document_id` and `chunk_index`, a pair that is unique in `chunks`, and returns it as a `SearchHit`. It returns `None` when the chunk is missing.

## What a hit holds

| Field | Value |
|---|---|
| `rank` | Position in the list, 1 is the best |
| `distance` | Cosine distance from ChromaDB. Lower is closer. `null` for a random chunk |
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
| **Calls** | Grunden.ai: one embedding of the question, and one rerank call in `/ask`, and in `/quiz` and `/exam/question` with a topic. A random draw and `get_source()` call nothing |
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
- **A random draw leaves out transcripts, exercise files and example data.** A question needs a chunk that explains something. In a sample, slides and markdown did that about twice as often as transcripts, and exercise files hold tasks to solve. The example data is text for the labs to work on, eight documents about animals and six articles. Counted on 2026-12-28, it was 98 of 1150 chunks in the draw across every course, and 40 to 52 percent of the draw in four AI courses. With a topic the search does the choosing, and every source type is included.

## Known limitations

- **A random draw across every course follows the number of chunks.** A course with more material is drawn more often.
- **The search covers the example data of the labs.** It is part of the corpus, so `/search`, `/ask`, and a quiz or an exam with a topic can use it as a source. Measured on 2026-12-28 with 111 searches on course topics, one had it among its ten sources: `Observability` in `ai_ops`. With an animal as the topic it varies: 9 of 10 sources for `kanin` and none for `fisk`.
