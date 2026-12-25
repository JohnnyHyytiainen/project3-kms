# test_extraction_ocr.py - Tester för ocr.py, uppslaget och urvalet av sidor
# Kod: Engelska
# Kommentarer: Svenska
# ====================
# Inga modell anrop i något av testerna, alla avskrifter är text skriven i testet
#
# A: Saknad fil ska ge en tom dict, extraction uppför sig så som den ska göra innan OCR
# B: Raderna ska läsas till {(file_hash, sida): text}, en tom avskrift är också en avskrift
# C: Urvalet, endast tomma pdf sidor, en gång per innehåll och inte dom som redan har en avskrift
# D: Regeln needs_ocr(), en sida utan text eller en sida med lite text bredvid en stor bild

import json

import fitz
import pytest

from kms.extraction.ocr import find_missing_pages, load_ocr_texts, needs_ocr
from kms.extraction.pdf_extractor import ExtractedPage
from kms.hashing import compute_file_hash


# ===== A: SAKNAD FIL =====
def test_load_ocr_texts_missing_file_gives_empty_dict(tmp_path):
    assert load_ocr_texts(tmp_path / "finns_inte.jsonl") == {}


# ===== B: RADERNA BLIR EN DICT MED (file_hash, sida) SOM KEY =====
def test_load_ocr_texts_keys_on_file_hash_and_page(tmp_path):
    path = tmp_path / "ocr_pages.jsonl"
    rows = [
        {"file_hash": "a" * 64, "page": 1, "text": "ssh - secure shell"},
        {"file_hash": "a" * 64, "page": 2, "text": ""},  # sidan utan text
        {"file_hash": "b" * 64, "page": 1, "text": "7 principles"},
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    assert load_ocr_texts(path) == {
        ("a" * 64, 1): "ssh - secure shell",
        ("a" * 64, 2): "",
        ("b" * 64, 1): "7 principles",
    }


# ===== C: URVALET AV SIDOR =====
def write_pdf(path, pages: list[str]) -> None:
    """
    Writes a PDF with one page per string, empty string gives a page without text.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as doc:
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        doc.save(path)


def test_find_missing_pages_selects_empty_pages_once_per_content(tmp_path, capsys):
    # Sida 1 har text, sida 2 är tom. Samma bytes ligger i två kurser.
    # Kopian kopieras som bytes, två PDF'er skrivna var för sig får olika id'n och datum.
    write_pdf(tmp_path / "kurs_a" / "slides.pdf", ["Text on page one", ""])
    (tmp_path / "kurs_b").mkdir()
    (tmp_path / "kurs_b" / "slides_copy.pdf").write_bytes(
        (tmp_path / "kurs_a" / "slides.pdf").read_bytes()
    )
    (tmp_path / "kurs_a" / "notes.md").write_text("# Rubrik\n", encoding="utf-8")
    (tmp_path / "kurs_a" / "broken.pdf").write_bytes(b"this is not a PDF\n")
    file_hash = compute_file_hash(tmp_path / "kurs_a" / "slides.pdf")

    missing = find_missing_pages(tmp_path, {})

    # En rad, bara den tomma sidan och bara en av de två kopiorna
    assert [(h, page) for _, h, page in missing] == [(file_hash, 2)]
    # Den trasiga filen ska hoppas över med ett meddelande, körningen ska fortsätta efter
    assert "[SKIPPING]" in capsys.readouterr().out

    # Med en sparad avskrift för sidan finns inget kvar att skriva av
    assert find_missing_pages(tmp_path, {(file_hash, 2): "avskrift"}) == []


# ===== D: REGELN FÖR VILKA SIDOR SOM SKRIVS AV =====
@pytest.mark.parametrize(
    ("text", "image_coverage", "expected"),
    [
        ("", 0.0, True),  # Har ingen text alls
        ("ETL\n(Load)", 0.77, True),  # En sidan med tabellen ETL vs ELT
        ("Bella the rabbit", 0.30, True),  # Precis på bildens gräns
        ("Bella the rabbit", 0.29, False),  # Bilden är för liten
        ("b" * 99, 0.77, True),  # Den sista längden som räknas som lite text
        ("b" * 100, 0.77, False),  # Sidan har egen text
    ],
)
def test_needs_ocr_selects_pages_with_their_content_in_an_image(
    text, image_coverage, expected
):
    page = ExtractedPage(page_number=1, text=text, image_coverage=image_coverage)

    assert needs_ocr(page) is expected
