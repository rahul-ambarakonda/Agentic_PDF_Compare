"""
Converts PDF pages to PNG bytes using PyMuPDF (fitz).
Returns a list of raw PNG bytes, one per page.
"""

import fitz  # pymupdf


def pdf_to_images(pdf_path: str, dpi: int = 300) -> list[bytes]:
    """
    Convert each page of a PDF to a PNG image.

    Args:
        pdf_path: Path to the PDF file
        dpi: Rendering resolution. 300 recommended for engineering drawings.

    Returns:
        List of PNG image bytes, one per page.
    """
    doc = fitz.open(pdf_path)
    images = []
    zoom = dpi / 72  # 72 is PyMuPDF's base DPI
    matrix = fitz.Matrix(zoom, zoom)

    for page_index in range(len(doc)):
        page = doc[page_index]
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        images.append(pixmap.tobytes("png"))

    doc.close()
    return images
