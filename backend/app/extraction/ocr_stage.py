"""Preprocessing + Tesseract + TrOCR for one image, with a disk cache for the few-shot example images."""
import hashlib
import io
import json
import time
from pathlib import Path

from PIL import Image

from app.config import settings
from app.ocr import preprocess, tesseract, trocr

CACHE_DIR = Path(__file__).resolve().parents[1] / "prompts" / "examples" / ".ocr_cache"


def run_ocr_on_image(img: Image.Image, use_trocr: bool | None = None) -> dict:
    """Return {'tesseract_text', 'mean_conf', 'trocr', 'preprocess', 'timings', 'tesseract_available'}."""
    use_trocr = settings.trocr_enabled if use_trocr is None else use_trocr
    timings = {}
    t = time.perf_counter()
    gray, binary, info = preprocess.preprocess_for_ocr(img)
    timings["preprocessing"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    ocr = tesseract.run_ocr(binary)
    timings["ocr"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    hw = []
    if use_trocr:
        regions = trocr.select_regions(binary, ocr["words"], settings.trocr_max_regions)
        hw = trocr.recognize_regions(gray, regions)
    timings["handwriting"] = round(time.perf_counter() - t, 3)
    return {"tesseract_text": ocr["text"], "mean_conf": ocr["mean_conf"], "tesseract_available": ocr["available"],
            "trocr": hw, "preprocess": info, "timings": timings}


def cached_ocr_for_example(path: Path, use_trocr: bool) -> dict:
    """Few-shot example images go through the same OCR as real requests; cache the result on disk."""
    with open(path, "rb") as f:
        data = f.read()
    key = hashlib.sha256(data + f"{tesseract.available()}-{use_trocr}".encode()).hexdigest()[:16]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / f"{path.stem}-{key}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    result = run_ocr_on_image(Image.open(io.BytesIO(data)).convert("RGB"), use_trocr=use_trocr)
    cache.write_text(json.dumps(result), encoding="utf-8")
    return result
