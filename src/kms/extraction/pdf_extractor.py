# pdf_extractor.py script för att extrahera data ifrån mina PDFer.
# Kod: Engelska
# Kommentarer: Svenska
#
# Extraherar ren text ur PDFs, sida för sida.
# Nivå 1 av grund före glans: get_text("text") default.
# Går över till dict läget eller pymupdf4llm visar sig behöva det(Största sannolikhet)

from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF


# ========== 1: DATACLASS för eget fel ==========
# Ger eget namn på felet för 'den här PDFen gick inte att läsa'
class PdfExtractionError(Exception):
    """
    Own coded Exception. Gets raised when a specific PDF cannot be read.

    Exists only so that nothing above this file has to import fitz to catch a broken file,
    module that owns the library should also own its errors name. PyMuPDF should not leak
    into every layer above this one. Swapping library later whould mean editing every class.
    """


# ===== 2: DATACLASS för ExtractedPage base class =====
# Strikt behållare för en sidas extraherade innehåll
# Decorator
@dataclass
class ExtractedPage:
    """
    One pages worth of extracted text, with its page number perserved.

    Dataclass instead of a plain string, same reasoning av DiscoveredFile in ingest.py script:
    Explicit field names, NO ambiguity later when this feeds Chunk.source_location during chunking phase.
    Page number MUST survive this step - Losing it here means it can NEVER be added back downstream.
    """

    page_number: int  # 1 indexerat, matchar hur en människa räknar sidor
    text: str


# ===== 3: EXTRACTION FUNKTION =====
# Funktion som öppnar och läser PDF, sida för sida.
def extract_pages(pdf_path: Path) -> list[ExtractedPage]:
    """
    Opens PDF and extracts text page by page.

    Level 1 in the ladder: page.get_text("text"),
    MuPDFs own block based extraction,
    verified against real multi-column layout to correctly separate colums.

    NOT escalated to use sort=True, testing showed merges of columns incorrectly.

    Returns a list rather than a generator - Unlike walk_source_files,
    later steps will need ALL pages of ONE document available at once to compare across pages,
    not a single pass stream.

    A file PyMuPDF cannot open as a PDF raises PdfExtractionError.
    Nothing else will be caught here.
    """
    try:
        doc = fitz.open(pdf_path)
    except fitz.FileDataError as e:
        raise PdfExtractionError(f"Cannot open {pdf_path.name} as a PDF: {e}") from e

    with doc:
        pages = [
            ExtractedPage(page_number=i + 1, text=page.get_text("text"))
            for i, page in enumerate(doc)
        ]
    return pages


# ===== 4: RENDERING av EN sida till bild ======
# OCR steget skickar en sida som bild. Renderingen bor här då modulen äger PyMuPDF
def render_page_png(pdf_path: Path, page_number: int, long_side_px: int) -> bytes:
    """
    Renders ONE page to PNG bytes, scaled to the pages longest side is long_side_px pixels.

    page_number is 1-indexed, the same numbering as ExtractedPage.page_number.
    This module owns PyMuPDF, so the OCR step receives bytes and never imports fitz.

    A file PyMuPDF can't open raises PdfExtractionError, same as extract_pages()
    """
    try:
        doc = fitz.open(pdf_path)
    except fitz.FileDataError as e:
        raise PdfExtractionError(f"Cannot open {pdf_path.name} as a PDF: {e}") from e

    with doc:
        page = doc[page_number - 1]
        # Skalan räknas på sidans LÄNGSTA sida. En liten och en stor sida får lika många pixlar
        zoom = long_side_px / max(page.rect.width, page.rect.height)
        return page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
