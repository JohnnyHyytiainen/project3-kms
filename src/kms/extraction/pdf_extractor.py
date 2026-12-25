# pdf_extractor.py script för att extrahera data ifrån mina PDFer.
# Kod: Engelska
# Kommentarer: Svenska
#
# Extraherar ren text ur PDFs, sida för sida.


from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

# CONSTANT för En bild som täcker minst så stor andel av sidan är sidans bakgrund
BACKGROUND_COVERAGE = 0.95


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
    image_coverage: float = 0.0  # Andel av sida som den största bilden täcker


# ===== 3: STÖRSTA BILDEN PÅ EN SIDA ======
def largest_image_coverage(page: fitz.Page) -> float:
    """
    The share of a PDF page that its largest image covers,
    values are: 0.0 to 1.0.

    An image that covers BACKGROUND_COVERAGE constant or more is the background
    of the slide and will be left out. A page without images gives 0.0.
    """
    page_area = page.rect.get_area()
    # & klipper i bilden mot sidans kant så att bara den synliga delen räknas med
    coverages = [
        (fitz.Rect(image["bbox"]) & page.rect).get_area() / page_area
        for image in page.get_image_info()
    ]
    return max((c for c in coverages if c < BACKGROUND_COVERAGE), default=0.0)


# ===== 4: EXTRACTION FUNKTION =====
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
            ExtractedPage(
                page_number=i + 1,
                text=page.get_text("text"),
                image_coverage=largest_image_coverage(page),
            )
            for i, page in enumerate(doc)
        ]
    return pages


# ===== 5: RENDERING av EN sida till bild ======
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
