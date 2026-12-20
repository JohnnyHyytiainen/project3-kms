# Ingestion

The first step of the pipeline. Ingestion finds every course file under `repos_for_data/`, works out which course it belongs to from its path, gives its content an identity with a SHA-256 hash, and registers it in Postgres with status `PENDING`. It reads the bytes of each file for the hash and never parses its text.

## Files

| File | Contents |
|---|---|
| `src/kms/ingestion/ingest.py` | `walk_source_files()` yields every pdf and markdown file one at a time and skips `.git`. `build_file_record()` derives filename, course tag, source type and source path from the path alone. `ingest_one_file()` registers one file. `run_ingestion()` loads what Postgres already knows, runs every file and prints a summary |
| `src/kms/ingestion/course_mapping.py` | `REPO_TO_COURSE_TAG` maps each course repository folder to a short course tag. `get_course_tag()` looks a folder up and stops the run on an unknown name. `get_mirror_course_tag()` removes the `_DONE` suffix from a transcript's mirror folder and looks up the rest |
| `src/kms/hashing.py` | `compute_file_hash()`: SHA-256 of the file's content, read in 8 KB blocks. Shared with extraction, which checks the file on disk against the same hash |

## Source types

| File | `source_type` | Course |
|---|---|---|
| `.pdf` in a course repository | `pdf` | The repository folder |
| `.md` in a course repository | `markdown` | The repository folder |
| `.md` under `youtube_transcripts/COMPLETE_COURSE_TRANSCRIPTS/<repo>_DONE/` | `transcript` | The mirror folder, with the `_DONE` suffix removed |

Each mirror folder carries the name of a course repository, so a transcript gets the same course tag as the course's slides and READMEs.

## Reads and writes

| | |
|---|---|
| **Reads** | The files under `repos_for_data/`. From Postgres, once per run: every `file_hash`, every `source_path` and every `course_tag` |
| **Writes** | `documents`: one row per new content, status `PENDING`. `source_files`: one row per file on disk. `courses`: one row the first time a course tag appears |

One run gives each file one of three outcomes:

| Outcome | When | Written |
|---|---|---|
| `NEW_DOCUMENT` | The content has never been seen | A row in `documents` and its first row in `source_files` |
| `NEW_COPY` | Known content at a new path | A row in `source_files` |
| `SKIPPED` | The file cannot be read, or the path is registered with the same content | Nothing |

Three situations stop the whole run: a registered path whose content has changed, a repository or mirror folder missing from `REPO_TO_COURSE_TAG`, and a transcript outside `COMPLETE_COURSE_TRANSCRIPTS/`.

## How it runs

```bash
uv run python -m kms.ingestion.ingest
```

The run ends with `Done. <n> new documents, <n> new copies, <n> skipped.` A second run over the same files skips every file. Changed course material goes through a full rebuild with `tools/rebuild.py`, see [commands.md](../commands.md#4-pipeline).

## Decisions worth knowing

- **Content and copies are separate tables.** The same README can sit in six course repositories. It becomes one row in `documents` and six rows in `source_files`, so the content is extracted and embedded once and still belongs to all six courses. See the [ERD](../architecture/erd/erd_model_v3.png).
- **Course tags come from an explicit mapping.** A tag guessed from the folder name with a pattern would mislabel files silently the first time a repository is renamed. An unknown folder stops the run with the name to add.
- **A changed file stops the run before anything is written.** A registered path with new content means the index is out of date, and only a full rebuild brings it up to date.
- **What Postgres knows is loaded once.** Three queries at the start of the run, then every file is looked up in memory. One query per file would grow with the corpus.
- **The unique constraints are a safety net.** The checks in `ingest_one_file()` decide every outcome. If Postgres still refuses a row, the `IntegrityError` becomes a loud stop with the path.
