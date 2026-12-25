# Extraction

The second step of the pipeline. Extraction turns every `PENDING` document into chunks in Postgres. It reads the source file from disk, checks it against the document's hash, splits it into sections by source type, cleans the text, fills empty pdf pages from the saved OCR transcriptions, measures the pdf pages, chunks the sections and writes the chunk rows. The document ends as `EXTRACTED`, or `FAILED` with a reason.

## Files

| File | Contents |
|---|---|
| `src/kms/extraction/extract.py` | One section builder per source type in the registry `SECTION_BUILDERS`, `make_vector_id()`, `measure_pages()`, `fill_empty_pages()`, `extract_one_document()` and `run_extraction()` |
| `src/kms/extraction/pdf_extractor.py` | `extract_pages()` reads the text of each page with PyMuPDF and measures how much of the page its largest image covers, in `largest_image_coverage()`. `render_page_png()` renders one page as an image for OCR. `PdfExtractionError` for a file PyMuPDF cannot open |
| `src/kms/extraction/cleaning.py` | `clean_text()`: removes HTML comments and known HTML tags, decodes entities, turns markdown images and links into their text, removes sound markers such as `[Music]` and tidies whitespace. Lines inside code blocks pass through untouched |
| `src/kms/extraction/chunker.py` | `Section`, `TextChunk`, `chunk_section()` and `chunk_document()`. Chunks of 1500 characters with 300 characters of overlap; text under 50 characters is dropped |
| `src/kms/extraction/ocr.py` | The OCR step, run on its own before extraction. `needs_ocr()` holds the rule for which pages it takes. Extraction uses only `load_ocr_texts()` and the limit `MAX_TEXT_CHARS` |

## Sections per source type

| `source_type` | One section per | `source_location` |
|---|---|---|
| `pdf` | Page | `{"page": 4}`, plus `"ocr": true` when the page has a transcription |
| `markdown` | Heading block. The heading stays in the text, and text before the first heading is its own section | `{"heading": "Globbing", "line_start": 1, "line_end": 20}` |
| `transcript` | Timestamp block. The front matter is removed and the timestamp moves out of the text | `{"timestamp": "01:04"}` |

## One document, in order

```
PENDING document
  -> read the first registered copy from disk, compare with documents.file_hash
  -> sections, by source type
  -> clean_text() on every section
  -> pdf only: empty and almost empty pages filled from data/ocr/ocr_pages.jsonl, then page metrics
  -> chunk_document(), with chunk_index running across the whole document
  -> delete earlier chunk rows of the document, insert the new ones, status EXTRACTED
```

| Result | When | `failure_reason` |
|---|---|---|
| `FAILED` | The file is missing where `source_files` points | `SOURCE_MISSING` |
| `FAILED` | PyMuPDF cannot open the pdf | `UNREADABLE_SOURCE` |
| `FAILED` | Zero chunks and zero characters of text | `NO_TEXT_EXTRACTED` |
| `FAILED` | Zero chunks, text exists, every section under 50 characters | `TEXT_BELOW_THRESHOLD` |
| Skipped | The file exists but cannot be read right now | The document stays `PENDING` for the next run |
| Run stops | The file's hash differs from `documents.file_hash` | Run `tools/rebuild.py` |

## Reads and writes

| | |
|---|---|
| **Reads** | `documents` with status `PENDING` and their `source_files`, the source files on disk, and `data/ocr/ocr_pages.jsonl` once per run |
| **Writes** | `chunks`: text, position, `source_location`, length and `vector_id`. `documents`: status, `failure_reason`, `error_message` and, for pdf, `page_count`, `empty_page_count` and `short_page_count` |

## How it runs

```bash
uv run python -m kms.extraction.ocr       # on a fresh clone or after a new pdf
uv run python -m kms.extraction.extract
```

Extraction prints `Loaded <n> OCR transcriptions`, `Found <n> PENDING documents` and ends with `DONE - <n> EXTRACTED, <n> FAILED, <n> SKIPPED.`

The OCR step takes every pdf page with its content in an image: a page that is empty after `clean_text()`, or a page with under 100 characters and an image over at least 30 percent of it. An image that covers 95 percent or more is the background of the slide and is left out. A page with no saved transcription is rendered as an image and sent to the answer model. Each transcription is appended to `data/ocr/ocr_pages.jsonl` with the file's hash and the page number as key. Identical files share a hash and are transcribed once.

## Decisions worth knowing

- **Cleaning runs once per section, before the page metrics and the chunker.** Both see the same text, so a short page means exactly a page the chunker dropped.
- **`vector_id` is a UUIDv5 of the file hash and the chunk's position.** The same content at the same position gets the same id on every run and every machine, and ChromaDB upserts on it.
- **The chunker is source-agnostic.** It knows text and location, measured in characters. Everything a source type needs happens in its section builder.
- **A failed document keeps its reason on its own row.** The four reasons are named after what is wrong in the document, so each one points to its own fix: OCR for no text, the threshold for short text.
- **OCR writes a file once, and extraction reads it.** A full rebuild makes no model calls for OCR, and the transcriptions stay the same between rebuilds.
- **A page keeps its own text, followed by the transcription.** The text layer is exact, and on a slide with animations it can lie hidden behind the image.
