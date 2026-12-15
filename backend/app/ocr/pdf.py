"""PDF invoices with PyMuPDF (FE524 Weeks 3/5): embedded text first, then render pages to PNG."""
import base64

import pymupdf

MAX_PAGES = 4


def pdf_pages(data: bytes) -> list[dict]:
    """Return [{'text', 'png_bytes', 'b64_png_data'}] for each page (no temp files needed)."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    pages = []
    for page in doc:
        if len(pages) >= MAX_PAGES:
            break
        text = page.get_text().strip()                 # text-based PDFs: exact embedded text
        mat = pymupdf.Matrix(2.0, 2.0)                 # resolution control
        pix = page.get_pixmap(matrix=mat)
        pix_bytes = pix.tobytes(output="png")
        b64_png_data = base64.b64encode(pix_bytes).decode("utf-8")
        pages.append({"text": text, "png_bytes": pix_bytes, "b64_png_data": b64_png_data})
    doc.close()
    return pages


def first_page_png(data: bytes) -> bytes:
    doc = pymupdf.open(stream=data, filetype="pdf")
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2.0, 2.0))
    out = pix.tobytes(output="png")
    doc.close()
    return out
