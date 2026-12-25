# ocr.py, script för att skriva av pdf-sidor som saknar text.
# Kod: Engelska
# Kommentarer: Svenska
#
# Körs för sig själv FÖRE full rebuild och när en ny PDF lagts till.
#  uv run python -m kms.extraction.ocr
# extraktionen läser filen som skrivs här och anropar aldrig modellen.

import base64
import json
from pathlib import Path

from openai import APIError, OpenAI

from kms.config import settings
from kms.extraction.cleaning import clean_text
from kms.extraction.pdf_extractor import (
    ExtractedPage,
    PdfExtractionError,
    extract_pages,
    render_page_png,
)
from kms.hashing import compute_file_hash
from kms.ingestion.ingest import walk_source_files

# root räknas utifrån filens plats(as always)
# ocr.py -> extraction -> kms -> src -> root
OCR_TEXTS_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "ocr" / "ocr_pages.jsonl"
)

# Längsta sidan(långsida) i pixlar. Nuvarande sidor med "chalkboard" är 1920x1080 pixlar
# från början, sidor som är mindre skalas upp till 1920x1080
LONG_SIDE_PX = 1920
# Sida med MINDRE tecken än så OCH en bild över minst 30 % av ytan har sitt innehåll i bilden.
MAX_TEXT_CHARS = 100
MIN_IMAGE_COVERAGE = 0.30

# Systemprompten för OCR instruktionerna.
# Versionen följer med varje sparad rad. Ändras instruktionen bumpas versionen
OCR_INSTRUCTION_VERSION = 1
OCR_INSTRUCTION = (
    "Transcribe all text in this image exactly as written, in its original language. "
    "Include text in code, tables and diagrams. "
    "Output only the transcribed text, no descriptions and no comments. "
    "If the image contains no text, output nothing."
)


# ===== 1: Uppslaget, det enda extraktionen använder =====
def load_ocr_texts(path: Path = OCR_TEXTS_PATH) -> dict[tuple[str, int], str]:
    """
    Reads the saved transcriptions into {(file_hash, page_number): text}.

    A missing file gives an empty dict, and every page without text stays empty,
    the same behaviour as before OCR existed.
    """
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {
            (row["file_hash"], row["page"]): row["text"] for row in map(json.loads, f)
        }


# ====== 2: Regel för vilka sodor som skrivs av =====
def needs_ocr(page: ExtractedPage) -> bool:
    """
    Will be True for a page which contents is an image.

    Either a PDF-page is without text after clean_text(),
    or it has fewer than MAX_TEXT_CHARS characters
    and an image that covers at least MIN_IMAGE_COVERAGE.
    """
    text = clean_text(page.text).strip()
    if not text:
        return True
    return len(text) < MAX_TEXT_CHARS and page.image_coverage >= MIN_IMAGE_COVERAGE


# ===== 3: Sidor utan text/som saknar text OCH saknar sparad avskrift ======
def find_missing_pages(
    repos_root: Path, ocr_texts: dict[tuple[str, int], str]
) -> list[tuple[Path, str, int]]:
    """
    Every (path, file_hash, page_number) that needs_ocr() selects
    and that has no saved transcription.

    The files comes from walk_source_fiiles(), the same walk as the ingestion.
    Identical files share file_hash, this way content is only transcribed once.
    """
    missing = []
    seen_hashes = set()
    for path in walk_source_files(repos_root):
        if path.suffix.lower() != ".pdf":
            continue
        file_hash = compute_file_hash(path)
        if file_hash in seen_hashes:
            continue
        seen_hashes.add(file_hash)

        try:
            pages = extract_pages(path)
        except PdfExtractionError as e:
            # Samma fil blir FAILED i extraktionen, här hoppas den bara över
            print(f"[SKIPPING] {e}")
            continue

        for page in pages:
            key = (file_hash, page.page_number)
            if needs_ocr(page) and key not in ocr_texts:
                missing.append((path, file_hash, page.page_number))
    return missing


# ===== 3: Anrop till modellen =====
def transcribe_page(client: OpenAI, png_bytes: bytes) -> str:
    """
    Sends one page image to ANSWER_MODEL and returns the transcribed text.

    The image goes as a base64 data URL in the OpenAI chat format for images.
    A page with no text gives an empty string.
    """
    encoded = base64.b64encode(png_bytes).decode("ascii")
    response = client.chat.completions.create(
        model=settings.ANSWER_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": OCR_INSTRUCTION},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{encoded}"},
                    },
                ],
            }
        ],
    )
    return response.choices[0].message.content or ""


# ===== 4: Körning =====
def run_ocr() -> None:
    """
    Transcribes every page missing from OCR_TEXTS_PATH and appends one row per page.

    Safe to stop and run again since written pages are skipped on the next run.
    A failed call is not written, so the next run retries that page.
    """
    ocr_texts = load_ocr_texts()
    missing = find_missing_pages(settings.COURSE_REPOS_ROOT, ocr_texts)
    print(f"{len(ocr_texts)} pages already transcribed, {len(missing)} to transcribe")
    if not missing:
        return

    # timeout i 120sek, en sida som hänger sig ska inte låsa körningen för länge.
    client = OpenAI(
        api_key=settings.ANSWER_API_KEY,
        base_url=settings.ANSWER_BASE_URL,
        timeout=120.0,
    )
    OCR_TEXTS_PATH.parent.mkdir(parents=True, exist_ok=True)

    failed = 0
    # "a" för append och lägg till sist i filen. flush() per rad behåller det som gjorts vid ett avbrott
    with OCR_TEXTS_PATH.open("a", encoding="utf-8") as out:
        for i, (path, file_hash, page_number) in enumerate(missing, start=1):
            try:
                png_bytes = render_page_png(path, page_number, LONG_SIDE_PX)
                text = transcribe_page(client, png_bytes)
            except APIError as e:
                failed += 1
                print(f"[{i}/{len(missing)}] FAILED {path.name} p.{page_number}: {e}")
                continue

            row = {
                "file_hash": file_hash,
                "page": page_number,
                "filename": path.name,
                "text": text,
                "model": settings.ANSWER_MODEL,
                "instruction_version": OCR_INSTRUCTION_VERSION,
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            print(
                f"[{i}/{len(missing)}] {path.name} p.{page_number}: {len(text)} chars"
            )

    print(
        f"DONE - {len(missing) - failed} transcribed, {failed} failed. "
        f"Failed pages are retried on the next run."
    )


# === ENTRYPOINT ===
if __name__ == "__main__":
    run_ocr()
