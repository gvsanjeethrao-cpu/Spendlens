"""Printed-text OCR with Tesseract (pytesseract), keeping word-level confidences."""
import os
import shutil
from functools import lru_cache

import numpy as np
import pytesseract

from app.config import settings

_WINDOWS_DEFAULTS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                     os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")]


@lru_cache(maxsize=1)
def tesseract_path() -> str | None:
    for cand in [settings.tesseract_cmd, shutil.which("tesseract"), *_WINDOWS_DEFAULTS]:
        if cand and os.path.exists(cand):
            return cand
    return None


def available() -> bool:
    path = tesseract_path()
    if path:
        pytesseract.pytesseract.tesseract_cmd = path
    return path is not None


def run_ocr(binary: np.ndarray) -> dict:
    """Return {'text', 'words': [{text, conf, box}], 'mean_conf'}; psm 4 suits single-column receipts."""
    if not available():
        return {"text": "", "words": [], "mean_conf": None, "available": False}
    config = "--oem 3 --psm 4"
    text = pytesseract.image_to_string(binary, config=config)
    data = pytesseract.image_to_data(binary, config=config, output_type=pytesseract.Output.DICT)
    words = []
    for i, w in enumerate(data["text"]):
        conf = float(data["conf"][i])
        if w.strip() and conf >= 0:
            words.append({"text": w, "conf": conf, "box": [data["left"][i], data["top"][i], data["width"][i], data["height"][i]]})
    mean = round(sum(w["conf"] for w in words) / len(words), 1) if words else None
    return {"text": text.strip(), "words": words, "mean_conf": mean, "available": True}
