"""Duplicate detection: SHA-256 of the original file (exact) + fuzzy vendor/date/total(/receipt #) match."""
import hashlib

from rapidfuzz import fuzz

from app.db.database import get_conn
from app.db.repository import normalize_vendor
from app.structure.schema import DuplicateMatch

VENDOR_SIMILARITY = 85


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_exact_duplicates(file_hash: str, exclude_id: int | None = None) -> list[DuplicateMatch]:
    with get_conn() as conn:
        rows = conn.execute("SELECT id FROM receipts WHERE file_hash = ? AND id != ?", (file_hash, exclude_id or -1)).fetchall()
    return [DuplicateMatch(receipt_id=r["id"], kind="exact", reason="Identical file (same SHA-256 hash) was already uploaded.") for r in rows]


def find_fuzzy_duplicates(vendor: str | None, date: str | None, amount_cents: int | None,
                          receipt_number: str | None = None, exclude_id: int | None = None) -> list[DuplicateMatch]:
    """Same date and total (+/-1 cent), similar vendor name; receipt numbers must agree when both exist."""
    if not (vendor and date and amount_cents is not None):
        return []
    norm = normalize_vendor(vendor) or ""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, vendor_name, receipt_number FROM receipts WHERE transaction_date = ? AND ABS(amount_cents - ?) <= 1 AND id != ?",
            (date, amount_cents, exclude_id or -1)).fetchall()
    matches = []
    for r in rows:
        score = fuzz.token_sort_ratio(norm, normalize_vendor(r["vendor_name"]) or "")
        if score < VENDOR_SIMILARITY:
            continue
        if receipt_number and r["receipt_number"]:
            if receipt_number.strip().lower() != r["receipt_number"].strip().lower():
                continue
            reason = f"Same vendor, date, total and receipt number as receipt #{r['id']}."
        else:
            reason = f"Same date and total, vendor name {score:.0f}% similar to receipt #{r['id']}."
        matches.append(DuplicateMatch(receipt_id=r["id"], kind="fuzzy", reason=reason))
    return matches
