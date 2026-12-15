"""Handwriting recognition with TrOCR (microsoft/trocr-base-handwritten, CPU).

The model is loaded lazily, once, and cached. It runs only on regions likely to contain
handwriting: low-Tesseract-confidence lines, lines near TIP / TOTAL / SIGNATURE, and the
bottom margin of the receipt.
"""
import os
import re
import threading

import numpy as np
from PIL import Image

from app.config import settings
from app.ocr.preprocess import find_text_lines

_lock = threading.Lock()
_model = None
_processor = None
KEYWORDS = re.compile(r"\b(tip|gratuity|total|signature|sign|note)\b", re.I)


def _load():
    global _model, _processor
    with _lock:
        if _model is None:
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            import torch  # noqa: F401  (imported lazily: heavy)
            import transformers
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel
            transformers.logging.set_verbosity_error()
            transformers.logging.disable_progress_bar()
            _processor = TrOCRProcessor.from_pretrained(settings.trocr_model)
            _model = VisionEncoderDecoderModel.from_pretrained(settings.trocr_model)
            _model.eval()
    return _processor, _model


def is_loaded() -> bool:
    return _model is not None


def select_regions(binary: np.ndarray, words: list[dict], max_regions: int) -> list[dict]:
    """Rank text-line boxes by how likely they are to hold handwriting."""
    H = binary.shape[0]
    lines = find_text_lines(binary)
    if not lines:
        return []
    ys = [b[1] for b in lines]
    content_top, content_bottom = min(ys), max(b[1] + b[3] for b in lines)
    bottom_cut = content_top + 0.5 * (content_bottom - content_top)
    candidates = []
    for (x, y, w, h) in lines:
        inside = [wd for wd in words if wd["box"][1] + wd["box"][3] / 2 >= y and wd["box"][1] + wd["box"][3] / 2 <= y + h]
        text = " ".join(wd["text"] for wd in inside)
        mean_conf = sum(wd["conf"] for wd in inside) / len(inside) if inside else None
        reasons = []
        if words and (mean_conf is None or mean_conf < 60):
            reasons.append("low_tesseract_confidence")
        if KEYWORDS.search(text):
            reasons.append("near_tip_total_signature")
        if y >= bottom_cut:
            reasons.append("bottom_margin")
        if reasons:
            score = 2 * ("near_tip_total_signature" in reasons) + 2 * ("low_tesseract_confidence" in reasons) + ("bottom_margin" in reasons)
            candidates.append({"box": [int(x), int(y), int(w), int(h)], "reasons": reasons, "score": score,
                               "tesseract_text": text, "tesseract_conf": mean_conf})
    candidates.sort(key=lambda c: (-c["score"], -c["box"][1]))  # ties: bottom-up (handwriting sits low)
    chosen = sorted(candidates[:max_regions], key=lambda c: c["box"][1])
    return chosen


def recognize_regions(gray: np.ndarray, regions: list[dict]) -> list[dict]:
    """Run TrOCR on each region crop. Returns regions with a 'trocr_text' field."""
    if not regions:
        return []
    processor, model = _load()
    import torch
    crops = []
    H, W = gray.shape[:2]
    for r in regions:
        x, y, w, h = r["box"]
        pad = 6
        crop = gray[max(0, y - pad):min(H, y + h + pad), max(0, x - pad):min(W, x + w + pad)]
        crops.append(Image.fromarray(crop).convert("RGB"))
    out = []
    with torch.no_grad():
        for i in range(0, len(crops), 4):
            pixel_values = processor(images=crops[i:i + 4], return_tensors="pt").pixel_values
            ids = model.generate(pixel_values, max_new_tokens=32)
            texts = processor.batch_decode(ids, skip_special_tokens=True)
            for r, t in zip(regions[i:i + 4], texts):
                out.append({**r, "trocr_text": t.strip()})
    return out
