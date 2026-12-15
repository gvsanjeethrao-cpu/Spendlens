"""Receipt-aware chunking (summary / line items / handwritten notes), plus the course's overlapping
`range()` chunking (Week 9) as a fallback for long raw OCR text."""
from app.rag.sanitize import neutralize
from app.validation.money import format_money

ITEMS_PER_CHUNK = 12
OCR_CHUNK_SIZE = 800      # characters
OCR_CHUNK_OVERLAP = 200   # characters
LONG_OCR_THRESHOLD = 1500


def overlapping_chunks(text: str, chunk_size: int = OCR_CHUNK_SIZE, overlap: int = OCR_CHUNK_OVERLAP) -> list[str]:
    """Week 9 pattern: fixed-size windows with overlap, stepping by chunk_size - overlap."""
    step = chunk_size - overlap
    return [text[i:i + chunk_size] for i in range(0, max(len(text) - overlap, 1), step)]


def _meta(r: dict, chunk_type: str) -> dict:
    date = r.get("transaction_date") or ""
    return {
        "receipt_id": int(r["id"]),
        "date": int(date.replace("-", "")) if date else 0,       # YYYYMMDD integer for range filters
        "date_iso": date,
        "category": r.get("category") or "Miscellaneous",
        "vendor": r.get("vendor_name") or "Unknown",
        "currency": r.get("currency") or "",
        "chunk_type": chunk_type,
        "has_handwritten_note": bool(r.get("handwritten_notes")),
        "is_demo": bool(r.get("is_demo")),
    }


def build_chunks(r: dict) -> list[dict]:
    """Return [{'id', 'document', 'metadata'}] for one confirmed receipt (dict from repository.get_receipt)."""
    cur = r.get("currency") or ""
    chunks = []
    summary = (
        f"Receipt from {r.get('vendor_name') or 'unknown vendor'} on {r.get('transaction_date') or 'unknown date'}. "
        f"Category: {r.get('category') or 'uncategorized'}. Total: {format_money(r.get('amount_cents'), cur)}. "
        f"Payment: {r.get('payment_method') or 'unknown'}."
    )
    if r.get("tip_cents"):
        summary += f" Tip: {format_money(r['tip_cents'], cur)}."
    if r.get("line_items"):
        summary += " Items: " + ", ".join(li["description"] for li in r["line_items"][:8] if li.get("description")) + "."
    chunks.append({"id": f"receipt-{r['id']}-summary", "document": neutralize(summary), "metadata": _meta(r, "summary")})

    items = r.get("line_items") or []
    for n, start in enumerate(range(0, len(items), ITEMS_PER_CHUNK)):
        lines = [f"Products purchased at {r.get('vendor_name') or 'unknown vendor'} on {r.get('transaction_date') or 'unknown date'}:"]
        for li in items[start:start + ITEMS_PER_CHUNK]:
            qty = f"{li['quantity']} x " if li.get("quantity") and li["quantity"] not in ("1", "1.00") else ""
            lines.append(f"- {qty}{li.get('description') or 'unreadable item'}: {format_money(li.get('line_total_cents'), cur)}")
        chunks.append({"id": f"receipt-{r['id']}-items-{n}", "document": neutralize("\n".join(lines)), "metadata": _meta(r, "line_items")})

    for n, note in enumerate(r.get("handwritten_notes") or []):
        doc = f"Handwritten note on the {r.get('vendor_name') or 'unknown vendor'} receipt from {r.get('transaction_date') or 'unknown date'}: {note}"
        chunks.append({"id": f"receipt-{r['id']}-note-{n}", "document": neutralize(doc), "metadata": _meta(r, "handwritten_note")})

    ocr = r.get("raw_ocr_text") or ""
    if len(ocr) > LONG_OCR_THRESHOLD:
        for n, piece in enumerate(overlapping_chunks(ocr)):
            chunks.append({"id": f"receipt-{r['id']}-ocr-{n}", "document": neutralize(piece), "metadata": _meta(r, "ocr_text")})
    return chunks
