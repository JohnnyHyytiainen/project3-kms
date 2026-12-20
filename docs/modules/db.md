# Database

The schema of the KMS: four tables in Postgres, defined as SQLAlchemy models in `src/kms/db/models.py` and created by the Alembic migrations in `alembic/versions/`. Postgres is the source of truth for the whole system; ChromaDB is built from it.

![ERD](../architecture/erd/erd_model_v3.png)

## Files

| File | Contents |
|---|---|
| `src/kms/db/models.py` | `Base`, the enums `DocumentStatus` and `FailureReason`, and the models `Document`, `Course`, `SourceFile` and `Chunk` |
| `alembic/env.py` | Connects Alembic to `settings.database_url` and to the models' metadata |
| `alembic/versions/` | One file per migration |

## Tables

| Table | One row per | Written by |
|---|---|---|
| `documents` | Unique content, identified by `file_hash`. Holds status, failure reason and pdf page metrics | Ingestion creates, extraction and embedding update |
| `source_files` | File on disk, identified by `source_path`. Links a document to a course | Ingestion |
| `courses` | Course, identified by `course_tag` | Ingestion |
| `chunks` | Chunk of a document, unique on `document_id` and `chunk_index`. Holds the text, its location and `vector_id` | Extraction |

## Status and failure reason

```
PENDING  --extraction-->  EXTRACTED  --embedding-->  EMBEDDED
    \
     --extraction-->  FAILED, with a failure_reason
```

| `failure_reason` | Meaning |
|---|---|
| `SOURCE_MISSING` | The file is gone from where `source_files` points |
| `UNREADABLE_SOURCE` | The file exists and cannot be opened |
| `NO_TEXT_EXTRACTED` | The file gave zero characters of text |
| `TEXT_BELOW_THRESHOLD` | The file gave text, and every section was too short to chunk |

Both columns are `VARCHAR` holding the enum's name. Raw SQL matches the name in capitals: `WHERE status = 'EMBEDDED'`.

## Migrations

| Revision | Date | Change |
|---|---|---|
| `04a60e3452ef` | 2026-07-03 | Initial schema |
| `3265b011cf26` | 2026-09-04 | `failure_reason` on documents |
| `ac3c4166d51d` | 2026-09-10 | Wider enum columns on documents |
| `8f74d8ed6718` | 2026-09-26 | `source_files` and `courses`, content separated from copies |
| `03d0e5acbd75` | 2026-10-04 | `vector_id` as a unique UUID, and the pdf page metrics |
| `3e2f1c194263` | 2026-10-04 | `vector_id` `NOT NULL` after the backfill |
| `df8bdcfdffcd` | 2026-10-25 | `s3_key` dropped from documents |
| `145c16390448` | 2026-12-20 | The unused `users` table dropped |

The commands for migrations are in [commands.md](../commands.md#3-database-schema).

## Decisions worth knowing

- **SQLAlchemy's ORM defines the schema.** The tables are Python classes in `models.py`. Alembic compares them with the database to generate each migration, the pipeline works with objects and their relationships, such as `document.source_files`, and SQLAlchemy writes the SQL. The unit tests run the same models on SQLite in memory.
- **Surrogate keys join, natural keys identify.** Every table has an integer `id` that Postgres counts up. The values that identify a row on their own, `file_hash`, `source_path`, `course_tag` and `vector_id`, are unique columns.
- **Content and copies are separate tables.** One content in six course repositories is one row in `documents` and six in `source_files`, so it is chunked and embedded once.
- **Status and failure reason are `VARCHAR` columns holding the enum's name.** A new status or failure reason is a code change and needs no migration.
- **Timestamps come from the database's clock.** `created_at` and `updated_at` use `now()` in Postgres, the same clock for every process that writes.
- **`source_location` is `JSONB`.** The location differs per source type: a page, a heading with lines, or a timestamp.
- **Deleting a document deletes its chunks and copies.** A course with copies cannot be deleted.
- **Migrations roll forward.** A migration that has run is never rewritten. A correction is a new migration.

## Known limitations

- **No users or per-user keys.** The API has one key. A `users` table for hashed per-user keys existed from the first migration and was never used; it was dropped on 2026-12-20.
