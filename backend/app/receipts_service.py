"""Receipt lifecycle: upload -> pending -> (review/edit) -> confirmed, with SQLite <-> Chroma sync.

Sync rules
  confirm -> embed and upsert chunks (receipt-{id}-summary / -items-{n} / -note-{n})
  edit    -> (if confirmed) delete that receipt's chunks, then re-embed and upsert
  delete  -> delete chunks from Chroma and rows from SQLite in one service function
"""
import json
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from app.config import settings
from app.db import repository as repo
from app.db.database import get_conn
from app.extraction.pipeline import STAGES, run_pipeline
from app.rag import vector_store
from app.structure.schema import ReceiptUpdate
from app.validation.checks import blocking_issues, final_amount_cents, normalize_date, validate_receipt
from app.validation.duplicates import find_exact_duplicates, find_fuzzy_duplicates, sha256_bytes
from app.validation.money import parse_quantity, to_cents

UPLOAD_DIR = settings.data_dir / "uploads"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".pdf", ".heic"}

_executor = ThreadPoolExecutor(max_workers=2)
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[-80:] or "receipt"


# ------------------------------------------------------------------------------ upload / jobs


def start_upload(data: bytes, file_name: str, mime: str | None) -> dict:
    ext = ("." + file_name.rsplit(".", 1)[-1].lower()) if "." in file_name else ""
    if ext not in ALLOWED:
        raise ServiceError(f"Unsupported file type '{ext}'. Upload an image or a PDF.")
    if not data:
        raise ServiceError("The uploaded file is empty.")
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "file_name": file_name, "status": "running", "stages": {s: "pending" for s in STAGES},
           "receipt_id": None, "error": None, "duplicates": []}
    with _jobs_lock:
        _jobs[job_id] = job
    _executor.submit(_run_job, job, data, file_name, mime)
    return job


def get_job(job_id: str) -> dict | None:
    with _jobs_lock:
        return _jobs.get(job_id)


def _run_job(job: dict, data: bytes, file_name: str, mime: str | None) -> None:
    def progress(stage: str, status: str) -> None:
        job["stages"][stage] = status
    try:
        job["receipt_id"] = process_document(data, file_name, mime, progress=progress)
        job["status"] = "done"
    except Exception as err:
        job["status"] = "error"
        job["error"] = f"{type(err).__name__}: {err}"
        for s, v in job["stages"].items():
            if v == "running":
                job["stages"][s] = "error"


def process_document(data: bytes, file_name: str, mime: str | None, progress=lambda s, st: None, is_demo: bool = False) -> int:
    """Run the full pipeline and save the result as a *pending* receipt. Returns the receipt id."""
    file_hash = sha256_bytes(data)
    exact = find_exact_duplicates(file_hash)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / f"{file_hash[:16]}_{_safe_name(file_name)}"
    if not path.exists():
        with open(path, "wb") as f:          # the original file is stored untouched
            f.write(data)

    result = run_pipeline(data, mime, repo.category_names(), progress=progress)
    rec, amount = result["record"], result["amount_cents"]
    with get_conn() as conn:
        rid = repo.insert_receipt(conn, file_hash=file_hash, file_path=str(path), file_name=file_name, mime_type=mime, is_demo=is_demo)
        repo.write_record(conn, rid, rec, amount)
    fuzzy = find_fuzzy_duplicates(rec["vendor_name"], rec["transaction_date"], amount, rec["receipt_number"], exclude_id=rid)
    dups = [d.model_dump() for d in exact + fuzzy]
    with get_conn() as conn:
        repo.set_processing_fields(
            conn, rid,
            raw_ocr_text=result["tesseract_text"],
            trocr_text="\n".join(r["trocr_text"] for r in result["trocr_regions"]),
            extraction_json=result["extraction"].model_dump_json(),
            validation_json=json.dumps([i.model_dump() for i in result["issues"]]),
            duplicate_json=json.dumps(dups),
            processing_json=json.dumps({**result["processing"], "trocr_regions": result["trocr_regions"]}, default=str),
        )
    return rid


# ------------------------------------------------------------------------------ edit / confirm / delete


def record_from_update(upd: ReceiptUpdate) -> dict:
    """User-edited decimal strings -> integer cents (deterministic)."""
    items = []
    for li in upd.line_items:
        if not any([li.description, li.quantity, li.unit_price, li.line_total]):
            continue
        q = parse_quantity(li.quantity)
        items.append({"description": li.description, "quantity": str(q) if q is not None else None,
                      "unit_price_cents": to_cents(li.unit_price), "line_total_cents": to_cents(li.line_total)})
    disc = to_cents(upd.discounts)
    return {
        "vendor_name": (upd.vendor_name or "").strip() or None,
        "transaction_date": normalize_date(upd.transaction_date),
        "transaction_time": upd.transaction_time or None,
        "receipt_number": upd.receipt_number or None,
        "subtotal_cents": to_cents(upd.subtotal), "tax_cents": to_cents(upd.tax),
        "discount_cents": abs(disc) if disc is not None else None, "tip_cents": to_cents(upd.tip),
        "printed_total_cents": to_cents(upd.printed_total), "handwritten_total_cents": to_cents(upd.handwritten_total),
        "currency": (upd.currency or "").upper().strip() or None, "payment_method": upd.payment_method or None,
        "category": upd.category or None, "category_confidence": 1.0 if upd.category else None,
        "line_items": items,
        "charges": [{"label": c.label, "amount_cents": to_cents(c.amount)} for c in upd.additional_charges if c.amount],
        "notes": [n.strip() for n in upd.handwritten_notes if n and n.strip()],
        "raw_amounts": {"subtotal": upd.subtotal, "tax": upd.tax, "discounts": upd.discounts, "tip": upd.tip,
                        "printed_total": upd.printed_total, "handwritten_total": upd.handwritten_total},
    }


def update_receipt(receipt_id: int, upd: ReceiptUpdate) -> dict:
    current = repo.get_receipt(receipt_id)
    if not current:
        raise ServiceError("Receipt not found.", 404)
    if upd.category and upd.category not in repo.category_names():
        raise ServiceError(f"Unknown category '{upd.category}'.")
    rec = record_from_update(upd)
    issues = validate_receipt(rec)
    amount = final_amount_cents(rec)
    dups = find_exact_duplicates(current["file_hash"], exclude_id=receipt_id) if current.get("file_hash") else []
    dups += find_fuzzy_duplicates(rec["vendor_name"], rec["transaction_date"], amount, rec["receipt_number"], exclude_id=receipt_id)
    with get_conn() as conn:
        repo.write_record(conn, receipt_id, rec, amount)
        repo.set_processing_fields(conn, receipt_id, validation_json=json.dumps([i.model_dump() for i in issues]),
                                   duplicate_json=json.dumps([d.model_dump() for d in dups]))
    if current["status"] == "confirmed":
        if blocking_issues(issues):
            raise ServiceError("A confirmed receipt must keep a vendor, date, currency and total.")
        _reembed(receipt_id)
    return repo.get_receipt(receipt_id)


def _reembed(receipt_id: int) -> None:
    vector_store.delete_receipt(receipt_id)
    vector_store.upsert_receipt(repo.get_receipt(receipt_id))


def confirm_receipt(receipt_id: int) -> dict:
    r = repo.get_receipt(receipt_id)
    if not r:
        raise ServiceError("Receipt not found.", 404)
    rec = {**r, "charges": r["additional_charges"], "notes": r["handwritten_notes"]}
    blocking = blocking_issues(validate_receipt(rec))
    if blocking:
        raise ServiceError("Cannot confirm yet: " + "; ".join(i.message for i in blocking))
    with get_conn() as conn:
        repo.set_processing_fields(conn, receipt_id, status="confirmed")
        conn.execute("UPDATE receipts SET confirmed_at = datetime('now') WHERE id = ?", (receipt_id,))
    try:
        _reembed(receipt_id)
    except Exception as err:
        with get_conn() as conn:   # keep SQLite and Chroma consistent: roll back to pending
            repo.set_processing_fields(conn, receipt_id, status="pending")
        raise ServiceError(f"Could not index the receipt for search ({type(err).__name__}: {err}).", 502)
    return repo.get_receipt(receipt_id)


def delete_receipt(receipt_id: int) -> None:
    r = repo.get_receipt(receipt_id)
    if not r:
        raise ServiceError("Receipt not found.", 404)
    vector_store.delete_receipt(receipt_id)
    with get_conn() as conn:
        conn.execute("DELETE FROM receipts WHERE id = ?", (receipt_id,))
        still_used = r.get("file_path") and conn.execute("SELECT 1 FROM receipts WHERE file_path = ?", (r["file_path"],)).fetchone()
    if r.get("file_path") and not still_used and not r.get("is_demo"):
        try:
            from pathlib import Path
            Path(r["file_path"]).unlink(missing_ok=True)
        except OSError:
            pass


def rebuild_index() -> dict:
    vector_store.reset_collection()
    with get_conn() as conn:
        ids = [row["id"] for row in conn.execute("SELECT id FROM receipts WHERE status = 'confirmed' ORDER BY id")]
    chunks = 0
    for rid in ids:
        chunks += vector_store.upsert_receipt(repo.get_receipt(rid))
    return {"receipts": len(ids), "chunks": chunks}
