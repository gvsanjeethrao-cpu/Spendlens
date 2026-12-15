"""Image preprocessing with Pillow + OpenCV. The original upload is never modified."""
import base64
import io

import cv2
import numpy as np
from PIL import Image, ImageOps

TARGET_WIDTH = 1400       # ~300 DPI for a 3-4.5 inch thermal receipt
LLM_MAX_SIDE = 1600


def load_image(data: bytes) -> Image.Image:
    """Open bytes and apply the EXIF orientation fix (phone photos are often stored rotated)."""
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def to_llm_b64(img: Image.Image) -> str:
    """Resize (keep aspect) and encode as base64 PNG for the multimodal model."""
    im = img.copy()
    im.thumbnail((LLM_MAX_SIDE, LLM_MAX_SIDE))
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def estimate_skew(binary_inv: np.ndarray) -> float:
    """Estimate text skew from the minimum-area rectangle around ink pixels (degrees)."""
    coords = np.column_stack(np.where(binary_inv > 0))
    if len(coords) < 500:
        return 0.0
    angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
    if angle > 45:
        angle -= 90
    elif angle < -45:
        angle += 90
    return float(angle) if abs(angle) <= 10 else 0.0


def rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.1:
        return gray
    h, w = gray.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_for_ocr(img: Image.Image) -> tuple[np.ndarray, np.ndarray, dict]:
    """Returns (enhanced_gray, binarized, info). enhanced_gray is used for TrOCR crops,
    binarized for Tesseract."""
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    scale = 1.0
    if gray.shape[1] < TARGET_WIDTH:
        scale = TARGET_WIDTH / gray.shape[1]
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif gray.shape[1] > TARGET_WIDTH * 2:
        scale = (TARGET_WIDTH * 2) / gray.shape[1]
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    denoised = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    rough = cv2.adaptiveThreshold(enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    angle = estimate_skew(rough)
    enhanced = rotate(enhanced, angle)
    binary = cv2.adaptiveThreshold(enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    paper = paper_mask(enhanced)
    if paper is not None:
        binary[paper == 0] = 255          # drop the photo background and paper edges
    info = {"scale": round(scale, 3), "deskew_degrees": round(angle, 2), "size": [int(binary.shape[1]), int(binary.shape[0])],
            "paper_detected": paper is not None,
            "steps": ["exif_orientation", "grayscale", "resize", "denoise", "clahe_contrast", "deskew", "adaptive_threshold", "paper_mask"]}
    return enhanced, binary, info


def paper_mask(gray: np.ndarray) -> np.ndarray | None:
    """Mask of the receipt paper (largest bright region), eroded so its edges are excluded.
    Returns None when the paper fills the frame (flat scans) or nothing sensible is found."""
    blur = cv2.GaussianBlur(gray, (9, 9), 0)
    _, th = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    contours, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    c = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(c) / (gray.shape[0] * gray.shape[1])
    if area < 0.15 or area > 0.97:
        return None
    mask = np.zeros_like(gray)
    cv2.drawContours(mask, [cv2.convexHull(c)], -1, 255, thickness=cv2.FILLED)
    return cv2.erode(mask, np.ones((25, 25), np.uint8))


def find_text_lines(binary: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Locate text lines (x, y, w, h) by dilating ink horizontally and taking contours."""
    inv = 255 - binary
    H0, W0 = binary.shape[:2]
    # Remove long straight strokes (paper edges, table borders) so they don't merge all lines into one blob.
    vert = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(40, H0 // 12))))
    horiz = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(60, W0 // 5), 1)))
    inv = cv2.subtract(inv, cv2.dilate(cv2.bitwise_or(vert, horiz), np.ones((5, 5), np.uint8)))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, binary.shape[1] // 40), 3))
    dil = cv2.dilate(inv, kernel, iterations=2)
    contours, _ = cv2.findContours(dil, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    H, W = binary.shape[:2]
    boxes = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if 14 <= h <= H * 0.12 and w >= 30 and w < W * 0.98:
            boxes.append((x, y, w, h))
    boxes.sort(key=lambda b: (b[1], b[0]))
    return boxes
