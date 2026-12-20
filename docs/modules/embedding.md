# Embedding

The third step of the pipeline. Embedding turns the chunks of every `EXTRACTED` document into vectors with `bge-m3` at Grunden.ai, writes them to the ChromaDB collection `kms_chunks`, and marks the document `EMBEDDED`. Reconciliation then checks that Postgres and ChromaDB hold the same chunks.

## Files

| File | Contents |
|---|---|
| `src/kms/embedding/constants.py` | Facts that belong to the index: Grunden.ai's address, 32 texts per call, 5 retries, the model `bge-m3`, 1024 dimensions and the collection name `kms_chunks` |
| `src/kms/embedding/embed.py` | `embed_texts()` sends texts in batches and returns the vectors in the same order. `embed_one_document()`, `require_embedding_ready()`, the two clients `get_openai_client()` and `get_chroma_client()`, and `run_embedding()` |
| `src/kms/embedding/reconcile.py` | `run_reconciliation()` and its three checks |

## What ChromaDB holds

One record per chunk:

| Field | Value |
|---|---|
| `id` | The chunk's `vector_id` from Postgres |
| `embedding` | 1024 floats from `bge-m3` |
| `document` | The chunk's text |
| `metadata` | `courses`, every course the content belongs to, and `source_type` |

Everything else about a chunk, such as its file, position and location in the file, is looked up in Postgres with the `vector_id`.

## One document, in order

```
EXTRACTED document
  -> its chunks from Postgres, sorted by chunk_index
  -> vectors from Grunden.ai, 32 texts per call
  -> upsert into ChromaDB on vector_id
  -> status EMBEDDED, commit
```

A connection error, a rate limit that remains after the retries, or a server error at Grunden.ai skips the document, which stays `EXTRACTED` for the next run. Any other error stops the run.

## Reconciliation

| Check | Fails when |
|---|---|
| Every chunk of an `EMBEDDED` document has a vector | A chunk row has no record in ChromaDB |
| Every vector has a chunk row | ChromaDB holds a record Postgres does not know |
| Every document has a course | A document has no row in `source_files` |

Every problem is listed with up to six ids, and the run ends with an error. A clean run prints `Reconciliation is OK: both directions are empty, every document has a course.`

## Reads and writes

| | |
|---|---|
| **Reads** | `documents` with status `EXTRACTED`, their `chunks`, and their courses through `source_files` |
| **Writes** | The ChromaDB collection `kms_chunks`, created with cosine distance on the first run. `documents.status` set to `EMBEDDED` |

## How it runs

```bash
uv run python -m kms.embedding.embed
uv run python -m kms.embedding.reconcile
```

Before any document is touched, the run checks that ChromaDB answers and makes one small embedding call to confirm the key, the model and the dimension. It ends with `DONE - <n> EMBEDDED, <n> SKIPPED. Collection holds <n> vectors.`

## Decisions worth knowing

- **Postgres is the truth, ChromaDB is a derivative.** The collection can be dropped and rebuilt from Postgres at any time, which is what `tools/rebuild.py` does.
- **The vectors are written first and the status last.** A crash between the two leaves the document `EXTRACTED`. The next run writes the same ids again, and the upsert replaces them.
- **Model, dimension and collection name live in code.** They belong to the index and are the same in every environment. A new model means a full rebuild, since questions and chunks must be embedded with the same model.
- **Each batch is checked for its count.** If Grunden.ai returned fewer vectors than texts, every vector after the gap would land on the wrong chunk, so the run stops.
- **ChromaDB runs as its own container, reached over HTTP.** The API can read while a rebuild writes, and the client package is pinned to the server's version.
