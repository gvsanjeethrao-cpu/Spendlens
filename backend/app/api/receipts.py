"""Receipt endpoints: upload (staged job), review, edit, confirm, delete, files, CSV export."""
import csv
import io
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from app import receipts_service as svc
from app.db import repository as repo
from app.db.database import get_conn
from app.ocr.pdf import first_page_png
from app.structure.schema import ReceiptUpdate
from app.validation.money import cents_to_str, to_cents

router = APIRouter(prefix="/api", tags=["receipts"])


def _err(e: svc.ServiceError):
    raise HTTPException(status_code=e.status, detail=str(e))


@router.post("/receipts/upload")
async def upload(files: list[UploadFile] = File(...)):
    jobs = []
    for f in files:
        data = await f.read()
        try:
            jobs.append(svc.start_upload(data, f.filename or "receipt", f.content_type))
        except svc.ServiceError as e:
            jobs.append({"id": None, "file_name": f.filename, "status": "error", "error": str(e), "stages": {}})
    return {"jobs": jobs}


@router.get("/jobs/{job_id}")
def job_status(job_id: str):
    job = svc.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@router.get("/receipts")
def list_receipts(status: str | None = None, search: str | None = None, category: str | None = None, vendor: str | None = None,
                  start_date: str | None = None, end_date: str | None = None, min_amount: str | None = None,
                  max_amount: str | None = None, currency: str | None = None, limit: int = Query(500, le=2000), offset: int = 0):
    return repo.list_receipts(status=status, search=search, category=category, vendor=vendor, start_date=start_date,
                              end_date=end_date, min_amount_cents=to_cents(min_amount), max_amount_cents=to_cents(max_amount),
                              currency=currency, limit=limit, offset=offset)


@router.get("/receipts/{receipt_id}")
def get_receipt(receipt_id: int):
    r = repo.get_receipt(receipt_id)
    if not r:
        raise HTTPException(404, "Receipt not found.")
    r.pop("file_path", None)
    return r


@router.put("/receipts/{receipt_id}")
def update_receipt(receipt_id: int, body: ReceiptUpdate):
    try:
        r = svc.update_receipt(receipt_id, body)
    except svc.ServiceError as e:
        _err(e)
    r.pop("file_path", None)
    return r


@router.post("/receipts/{receipt_id}/confirm")
def confirm(receipt_id: int):
    try:
        r = svc.confirm_receipt(receipt_id)
    except svc.ServiceError as e:
        _err(e)
    r.pop("file_path", None)
    return r


@router.delete("/receipts/{receipt_id}")
def delete(receipt_id: int):
    try:
        svc.delete_receipt(receipt_id)
    except svc.ServiceError as e:
        _err(e)
    return {"deleted": receipt_id}


def _file(receipt_id: int) -> tuple[Path, dict]:
    r = repo.get_receipt(receipt_id)
    if not r or not r.get("file_path") or not Path(r["file_path"]).exists():
        raise HTTPException(404, "No original file for this receipt.")
    return Path(r["file_path"]), r


@router.get("/receipts/{receipt_id}/file")
def original_file(receipt_id: int):
    path, r = _file(receipt_id)
    return FileResponse(path, media_type=r.get("mime_type") or None, filename=r.get("file_name") or path.name)


@router.get("/receipts/{receipt_id}/preview")
def preview(receipt_id: int):
    """An image the browser can show: the original image, or page 1 of a PDF rendered with PyMuPDF."""
    path, r = _file(receipt_id)
    with open(path, "rb") as f:
        data = f.read()
    if data[:5] == b"%PDF-":
        return Response(first_page_png(data), media_type="image/png")
    return FileResponse(path, media_type=r.get("mime_type") or "image/jpeg")


@router.get("/export/expenses.csv")
def export_expenses():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["receipt_id", "status", "date", "time", "vendor", "category", "currency", "subtotal", "tax", "discount", "tip",
                "printed_total", "handwritten_total", "amount", "payment_method", "receipt_number", "is_demo", "notes"])
    with get_conn() as conn:
        for r in conn.execute("""SELECT r.*, (SELECT group_concat(text, ' | ') FROM handwritten_notes h WHERE h.receipt_id = r.id) AS notes
                                 FROM receipts r ORDER BY transaction_date, id"""):
            w.writerow([r["id"], r["status"], r["transaction_date"], r["transaction_time"], r["vendor_name"], r["category"], r["currency"],
                        cents_to_str(r["subtotal_cents"]), cents_to_str(r["tax_cents"]), cents_to_str(r["discount_cents"]),
                        cents_to_str(r["tip_cents"]), cents_to_str(r["printed_total_cents"]), cents_to_str(r["handwritten_total_cents"]),
                        cents_to_str(r["amount_cents"]), r["payment_method"], r["receipt_number"], r["is_demo"], r["notes"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=spendlens_expenses.csv"})


@router.get("/export/line_items.csv")
def export_line_items():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["receipt_id", "date", "vendor", "currency", "position", "description", "quantity", "unit_price", "line_total"])
    with get_conn() as conn:
        for r in conn.execute("""SELECT li.*, r.transaction_date, r.vendor_name, r.currency FROM line_items li
                                 JOIN receipts r ON r.id = li.receipt_id ORDER BY r.transaction_date, r.id, li.position"""):
            w.writerow([r["receipt_id"], r["transaction_date"], r["vendor_name"], r["currency"], r["position"], r["description"],
                        r["quantity"], cents_to_str(r["unit_price_cents"]), cents_to_str(r["line_total_cents"])])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=spendlens_line_items.csv"})
