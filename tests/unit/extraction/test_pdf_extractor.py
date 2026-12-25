# test_pdf_extractor.py script - Unit tester för pdf_extractor.py, botten av test pyramiden
# Kod: Engelska
# Kommentarer: Svenska
# ====================
# Testerna är uppdelade i fyra delar (A-D)
#
# A: Test för bytes som inte är en PDF. Ska kasta PdfExtractionError
#
# B: Test för tom fil. Ska kasta PdfExtractionError, EmptyFileError.
#
# C: render_page_png() skalar sidans längsta sida till long_side_px, liggande och stående sida
#
# D: render_page_png() på en tom fil kastar PdfExtractionError, samma som extract_pages()
#
# E: image_coverage är den största bildens andel av sidan, en bakgrundsbild räknas bort

import struct

import fitz
import pytest

from kms.extraction.pdf_extractor import (
    PdfExtractionError,
    extract_pages,
    render_page_png,
)
# extract_pages - Filer som inte går att öppna som PDF
# PyMuPDF kastar sina egna fel som ärger RuntimeError, pdf_extractor.py scriptet


# ===== A: Fel bytes i filen =====
def test_extract_pages_raises_on_bytes_that_are_not_a_pdf(tmp_path):
    pdf_path = tmp_path / "broken.pdf"
    pdf_path.write_bytes(b"this is not a PDF\n")

    with pytest.raises(PdfExtractionError):
        extract_pages(pdf_path)


# ===== B: Tom fil. PyMuPDF ska kasta EmptyFileError, en sub-class till FileDataError =====
def test_extract_pages_raises_on_empty_file(tmp_path):
    pdf_path = tmp_path / "empty.pdf"
    pdf_path.write_bytes(b"")

    with pytest.raises(PdfExtractionError):
        extract_pages(pdf_path)


# ===== C: Renderingen skalar efter sidans LÄNGSTA sida =====
# En PNG börjar med 8 bytes som signatur,
# Sen finns ett IHDR-block där bredd och höjd ligger på byte 16-24
@pytest.mark.parametrize(
    ("page_size", "expected_pixels"),
    [
        ((720, 405), (1920, 1080)),  # liggande sida, som Psycopg-slides
        ((405, 720), (1080, 1920)),  # stående sida
    ],
)
def test_render_page_png_scales_the_longest_side(tmp_path, page_size, expected_pixels):
    pdf_path = tmp_path / "slide.pdf"
    with fitz.open() as doc:
        doc.new_page(width=page_size[0], height=page_size[1])
        doc.save(pdf_path)

    png = render_page_png(pdf_path, 1, 1920)

    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", png[16:24]) == expected_pixels


# ===== D: En helt TOM fil. Samma fel som extract_pages() =====
def test_render_page_png_raises_on_empty_file(tmp_path):
    pdf_path = tmp_path / "empty.pdf"
    pdf_path.write_bytes(b"")

    with pytest.raises(PdfExtractionError):
        render_page_png(pdf_path, 1, 1920)


# ===== E: Största bildens andel av sidan, här räknas bakgrunden bort =====
def test_extract_pages_measures_the_largest_image_without_the_background(tmp_path):
    pdf_path = tmp_path / "slides.pdf"
    # En bild med bara en färg räcker, det är bara ytan den täcker som mäts
    image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 10, 10), False).tobytes("png")
    with fitz.open() as doc:
        # Sida 1, bara en bakgrund över hela sidan, en bild på halva och en liten ikon
        page = doc.new_page(width=800, height=400)
        for rect in [(0, 0, 800, 400), (0, 0, 400, 400), (700, 0, 780, 40)]:
            page.insert_image(rect, stream=image, keep_proportion=False)
        # Sida 2, bara bakgrunden
        page = doc.new_page(width=800, height=400)
        page.insert_image((0, 0, 800, 400), stream=image, keep_proportion=False)
        # Sida 3, helt tomt och ingen bild alls
        doc.new_page(width=800, height=400)
        doc.save(pdf_path)

    coverages = [page.image_coverage for page in extract_pages(pdf_path)]

    assert coverages == pytest.approx([0.5, 0.0, 0.0], abs=0.01)
