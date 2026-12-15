"""Hybrid extraction pipeline (production):

  1. Preprocessing (Pillow/OpenCV; PDFs rendered with PyMuPDF)
  2. Printed-text OCR (Tesseract, word confidences)
  3. Handwriting recognition (TrOCR on likely handwriting regions)
  4. Multimodal LLM interpretation (one responses.parse call: image + <tesseract_ocr> + <trocr_handwriting>)
  5. Deterministic validation (Decimal / integer cents) + categorization + duplicate detection
"""
import io
import time
from collections.abc import Callable

from PIL import Image

from app.categorization import categorizer
from app.config import settings
from app.extraction.llm_extract import extract_receipt
from app.extraction.ocr_stage import run_ocr_on_image
from app.ocr import pdf as pdf_mod
from app.ocr import preprocess, tesseract
from app.prompts.extraction import ocr_block
from app.structure.schema import ReceiptExtraction
from app.validation.checks import final_amount_cents, normalize_extraction, validate_receipt

STAGES = ["preprocessing", "ocr", "handwriting", "extraction", "validation"]
Progress = Callable[[str, str], None]  # (stage, status) where status in {"running", "done", "skipped"}


def _noop(stage: str, status: str) -> None:
    pass


def is_pdf(data: bytes, mime: str | None) -> bool:
    return (mime or "").endswith("pdf") or data[:5] == b"%PDF-"


def load_pages(data: bytes, mime: str | None) -> tuple[list[Image.Image], list[str], str]:
    """Return (page images, base64 PNGs for the LLM, embedded PDF text)."""
    if is_pdf(data, mime):
        pages = pdf_mod.pdf_pages(data)
        images = [Image.open(io.BytesIO(p["png_bytes"])).convert("RGB") for p in pages]
        return images, [p["b64_png_data"] for p in pages], "\n\n".join(p["text"] for p in pages if p["text"])
    img = preprocess.load_image(data)
    return [img], [preprocess.to_llm_b64(img)], ""


def run_pipeline(data: bytes, mime: str | None, categories: list[str], progress: Progress = _noop,
                 use_trocr: bool | None = None) -> dict:
    timings: dict[str, float] = {}
    use_trocr = settings.trocr_enabled if use_trocr is None else use_trocr

    progress("preprocessing", "running")
    t0 = time.perf_counter()
    images, images_b64, pdf_text = load_pages(data, mime)
    text_pdf = bool(pdf_text.strip())
    timings["load"] = round(time.perf_counter() - t0, 3)

    ocr_texts, hw_regions, pre_info, notes = [], [], [], []
    for i, img in enumerate(images):
        # Text-based PDFs already carry exact text: skip OCR/TrOCR for them.
        if text_pdf:
            break
        res = run_ocr_on_image(img, use_trocr=use_trocr)
        if i == 0:
            progress("preprocessing", "done")
            progress("ocr", "running")
        ocr_texts.append(res["tesseract_text"])
        hw_regions += [{**r, "page": i} for r in res["trocr"]]
        pre_info.append(res["preprocess"])
        for k, v in res["timings"].items():
            timings[k] = round(timings.get(k, 0) + v, 3)
    tess_ok = tesseract.available()
    if text_pdf:
        progress("preprocessing", "done")
        notes.append("Text-based PDF: used embedded text instead of OCR.")
        progress("ocr", "skipped")
        progress("handwriting", "skipped")
    else:
        progress("ocr", "done" if tess_ok else "skipped")
        if not tess_ok:
            notes.append("Tesseract is not installed: printed-text OCR was skipped (set TESSERACT_CMD).")
        progress("handwriting", "done" if use_trocr else "skipped")

    progress("extraction", "running")
    t = time.perf_counter()
    tesseract_text = "\n\n".join(ocr_texts)
    trocr_lines = [r["trocr_text"] for r in hw_regions]
    block = ocr_block(tesseract_text, trocr_lines, tess_ok or text_pdf, pdf_text=pdf_text or None)
    extraction: ReceiptExtraction = extract_receipt(images_b64[:3], block, categories, use_trocr=use_trocr)
    timings["extraction"] = round(time.perf_counter() - t, 3)
    progress("extraction", "done")

    progress("validation", "running")
    t = time.perf_counter()
    rec = normalize_extraction(extraction)
    if rec.get("category") not in categories:
        rec["category"] = None
    # Categorization: reuse the extraction's suggestion when kNN agrees, else retrieval few-shot.
    try:
        text = categorizer.describe(rec["vendor_name"], extraction.handwritten_total or extraction.printed_total,
                                    [li["description"] for li in rec["line_items"]], rec["currency"])
        pred, example_ids, llm_called = categorizer.categorize_receipt(
            text, categories, extraction.category, extraction.category_confidence)
        rec["category"], rec["category_confidence"] = pred.category, pred.confidence
        categorization = {"category": pred.category, "confidence": pred.confidence, "rationale": pred.rationale,
                          "retrieved_example_receipt_ids": example_ids, "extraction_suggestion": extraction.category,
                          "llm_call": llm_called}
    except Exception as err:  # keep the extraction's own suggestion if categorization fails
        categorization = {"error": f"{type(err).__name__}: {err}", "extraction_suggestion": extraction.category}
    issues = validate_receipt(rec, extraction.uncertain_fields, [n.model_dump() for n in extraction.field_notes])
    timings["validation"] = round(time.perf_counter() - t, 3)
    progress("validation", "done")

    return {
        "extraction": extraction,
        "record": rec,
        "amount_cents": final_amount_cents(rec),
        "issues": issues,
        "tesseract_text": tesseract_text or pdf_text,
        "trocr_regions": hw_regions,
        "processing": {"timings": timings, "preprocess": pre_info, "notes": notes, "pages": len(images),
                       "tesseract_available": tess_ok, "trocr_enabled": use_trocr, "text_pdf": text_pdf,
                       "categorization": categorization, "model": settings.openai_model},
    }
