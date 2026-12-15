"""Data access for receipts, categories, settings and conversations (parameterized SQL only)."""
import json
import re
import sqlite3

from app.db.database import get_conn, rows_to_dicts
from app.validation.money import cents_to_str

_SUFFIXES = re.compile(r"\b(?:inc|llc|ltd|co|corp|store)\b\.?|#\s*\d+|\bno\.?\s*\d+\b", re.I)


def normalize_vendor(name: str | None) -> str | None:
    """'TRADER JOE'S #552' -> 'trader joes'. Used for vendor grouping and fuzzy duplicate matching."""
    if not name:
        return None
    n = name.lower().replace("&", " and ").replace("'", "")
    n = _SUFFIXES.sub(" ", n)
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n or None


def upsert_vendor(conn: sqlite3.Connection, display_name: str | None) -> int | None:
    norm = normalize_vendor(display_name)
    if not norm:
        return None
    row = conn.execute("SELECT id FROM vendors WHERE normalized_name = ?", (norm,)).fetchone()
    if row:
        return row["id"]
    return conn.execute("INSERT INTO vendors(normalized_name, display_name) VALUES (?, ?)", (norm, display_name.strip())).lastrowid


def _date_int(iso: str | None) -> int | None:
    return int(iso.replace("-", "")) if iso and re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso) else None


RECORD_COLUMNS = ["vendor_name", "transaction_date", "transaction_time", "receipt_number", "currency", "subtotal_cents",
                  "tax_cents", "discount_cents", "tip_cents", "printed_total_cents", "handwritten_total_cents",
                  "payment_method", "category", "category_confidence"]


def write_record(conn: sqlite3.Connection, receipt_id: int, rec: dict, amount_cents: int | None) -> None:
    """Write the normalized fields of a receipt and replace its line items, charges and notes."""
    vendor_id = upsert_vendor(conn, rec.get("vendor_name"))
    charges_cents = sum((c.get("amount_cents") or 0) for c in rec.get("charges") or []) if rec.get("charges") else None
    sets = ", ".join(f"{c} = ?" for c in RECORD_COLUMNS)
    conn.execute(
        f"UPDATE receipts SET {sets}, vendor_id = ?, date_int = ?, charges_cents = ?, amount_cents = ?, updated_at = datetime('now') WHERE id = ?",
        [rec.get(c) for c in RECORD_COLUMNS] + [vendor_id, _date_int(rec.get("transaction_date")), charges_cents, amount_cents, receipt_id],
    )
    conn.execute("DELETE FROM line_items WHERE receipt_id = ?", (receipt_id,))
    conn.execute("DELETE FROM additional_charges WHERE receipt_id = ?", (receipt_id,))
    conn.execute("DELETE FROM handwritten_notes WHERE receipt_id = ?", (receipt_id,))
    conn.executemany(
        "INSERT INTO line_items(receipt_id, position, description, quantity, unit_price_cents, line_total_cents) VALUES (?, ?, ?, ?, ?, ?)",
        [(receipt_id, i, li.get("description"), li.get("quantity"), li.get("unit_price_cents"), li.get("line_total_cents"))
         for i, li in enumerate(rec.get("line_items") or [])],
    )
    conn.executemany("INSERT INTO additional_charges(receipt_id, label, amount_cents) VALUES (?, ?, ?)",
                     [(receipt_id, c.get("label"), c.get("amount_cents")) for c in rec.get("charges") or []])
    conn.executemany("INSERT INTO handwritten_notes(receipt_id, text) VALUES (?, ?)",
                     [(receipt_id, n) for n in rec.get("notes") or []])


def insert_receipt(conn: sqlite3.Connection, *, file_hash: str | None, file_path: str | None, file_name: str | None,
                   mime_type: str | None, is_demo: bool = False, status: str = "pending") -> int:
    return conn.execute(
        "INSERT INTO receipts(status, is_demo, file_hash, file_path, file_name, mime_type) VALUES (?, ?, ?, ?, ?, ?)",
        (status, int(is_demo), file_hash, file_path, file_name, mime_type),
    ).lastrowid


def set_processing_fields(conn: sqlite3.Connection, receipt_id: int, **fields) -> None:
    allowed = {"raw_ocr_text", "trocr_text", "extraction_json", "validation_json", "duplicate_json", "processing_json", "status", "confirmed_at"}
    cols = [k for k in fields if k in allowed]
    if not cols:
        return
    conn.execute(f"UPDATE receipts SET {', '.join(f'{c} = ?' for c in cols)}, updated_at = datetime('now') WHERE id = ?",
                 [fields[c] for c in cols] + [receipt_id])


def _with_amounts(r: dict) -> dict:
    for col in list(r.keys()):
        if col.endswith("_cents"):
            r[col.removesuffix("_cents")] = cents_to_str(r[col])
    return r


def get_receipt(receipt_id: int, conn: sqlite3.Connection | None = None) -> dict | None:
    def _load(c: sqlite3.Connection) -> dict | None:
        row = c.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,)).fetchone()
        if not row:
            return None
        r = _with_amounts(dict(row))
        r["line_items"] = [_with_amounts(d) for d in rows_to_dicts(c.execute(
            "SELECT id, position, description, quantity, unit_price_cents, line_total_cents FROM line_items WHERE receipt_id = ? ORDER BY position",
            (receipt_id,)))]
        r["additional_charges"] = [_with_amounts(d) for d in rows_to_dicts(c.execute(
            "SELECT id, label, amount_cents FROM additional_charges WHERE receipt_id = ?", (receipt_id,)))]
        r["handwritten_notes"] = [d["text"] for d in rows_to_dicts(c.execute(
            "SELECT text FROM handwritten_notes WHERE receipt_id = ? ORDER BY id", (receipt_id,)))]
        for key in ("extraction_json", "validation_json", "duplicate_json", "processing_json"):
            r[key.removesuffix("_json")] = json.loads(r.pop(key)) if r.get(key) else None
        r["is_demo"] = bool(r["is_demo"])
        return r

    if conn is not None:
        return _load(conn)
    with get_conn() as c:
        return _load(c)


def list_receipts(*, status: str | None = None, search: str | None = None, category: str | None = None,
                  vendor: str | None = None, start_date: str | None = None, end_date: str | None = None,
                  min_amount_cents: int | None = None, max_amount_cents: int | None = None,
                  currency: str | None = None, limit: int = 500, offset: int = 0) -> list[dict]:
    where, params = ["1=1"], []
    if status:
        where.append("r.status = ?"); params.append(status)
    if category:
        where.append("r.category = ?"); params.append(category)
    if vendor:
        where.append("r.vendor_name = ?"); params.append(vendor)
    if currency:
        where.append("r.currency = ?"); params.append(currency)
    if start_date:
        where.append("r.transaction_date >= ?"); params.append(start_date)
    if end_date:
        where.append("r.transaction_date <= ?"); params.append(end_date)
    if min_amount_cents is not None:
        where.append("r.amount_cents >= ?"); params.append(min_amount_cents)
    if max_amount_cents is not None:
        where.append("r.amount_cents <= ?"); params.append(max_amount_cents)
    if search:
        like = f"%{search.lower()}%"
        where.append("""(LOWER(COALESCE(r.vendor_name,'')) LIKE ? OR LOWER(COALESCE(r.category,'')) LIKE ?
            OR EXISTS (SELECT 1 FROM line_items li WHERE li.receipt_id = r.id AND LOWER(COALESCE(li.description,'')) LIKE ?)
            OR EXISTS (SELECT 1 FROM handwritten_notes hn WHERE hn.receipt_id = r.id AND LOWER(hn.text) LIKE ?))""")
        params += [like, like, like, like]
    sql = f"""SELECT r.id, r.status, r.is_demo, r.vendor_name, r.transaction_date, r.transaction_time, r.currency,
                     r.amount_cents, r.tip_cents, r.category, r.payment_method, r.file_name, r.mime_type, r.created_at,
                     (SELECT COUNT(*) FROM line_items li WHERE li.receipt_id = r.id) AS item_count,
                     (SELECT COUNT(*) FROM handwritten_notes hn WHERE hn.receipt_id = r.id) AS note_count,
                     r.validation_json
              FROM receipts r WHERE {' AND '.join(where)}
              ORDER BY COALESCE(r.transaction_date, substr(r.created_at, 1, 10)) DESC, r.id DESC LIMIT ? OFFSET ?"""
    params += [limit, offset]
    with get_conn() as conn:
        out = []
        for d in rows_to_dicts(conn.execute(sql, params)):
            issues = json.loads(d.pop("validation_json") or "[]")
            d["issue_count"] = len([i for i in issues if i["kind"] in ("missing", "inconsistent", "uncertain")])
            d["is_demo"] = bool(d["is_demo"])
            out.append(_with_amounts(d))
        return out


def receipt_exists(receipt_id: int) -> bool:
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM receipts WHERE id = ?", (receipt_id,)).fetchone() is not None


def existing_receipt_ids(ids: list[int]) -> set[int]:
    if not ids:
        return set()
    with get_conn() as conn:
        q = f"SELECT id FROM receipts WHERE status = 'confirmed' AND id IN ({','.join('?' * len(ids))})"
        return {r["id"] for r in conn.execute(q, ids)}


# -------------------------------------------------------------------- categories / settings


def list_categories() -> list[dict]:
    with get_conn() as conn:
        return rows_to_dicts(conn.execute("""SELECT c.id, c.name, c.color,
            (SELECT COUNT(*) FROM receipts r WHERE r.category = c.name) AS receipt_count FROM categories c ORDER BY c.id"""))


def category_names() -> list[str]:
    return [c["name"] for c in list_categories()]


def add_category(name: str, color: str) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO categories(name, color) VALUES (?, ?)", (name.strip(), color))


def rename_category(cat_id: int, name: str, color: str | None) -> str:
    with get_conn() as conn:
        old = conn.execute("SELECT name, color FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not old:
            raise KeyError("category not found")
        conn.execute("UPDATE categories SET name = ?, color = ? WHERE id = ?", (name.strip(), color or old["color"], cat_id))
        conn.execute("UPDATE receipts SET category = ? WHERE category = ?", (name.strip(), old["name"]))
        return old["name"]


def delete_category(cat_id: int) -> None:
    with get_conn() as conn:
        row = conn.execute("SELECT name FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not row:
            raise KeyError("category not found")
        conn.execute("UPDATE receipts SET category = 'Miscellaneous' WHERE category = ?", (row["name"],))
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))


def get_setting(key: str, default: str | None = None) -> str | None:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO app_settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


# -------------------------------------------------------------------- conversations


def create_conversation(title: str) -> int:
    with get_conn() as conn:
        return conn.execute("INSERT INTO conversations(title) VALUES (?)", (title[:80],)).lastrowid


def add_message(conversation_id: int, role: str, content: str, payload: dict | None = None) -> int:
    with get_conn() as conn:
        conn.execute("UPDATE conversations SET updated_at = datetime('now') WHERE id = ?", (conversation_id,))
        return conn.execute("INSERT INTO messages(conversation_id, role, content, payload_json) VALUES (?, ?, ?, ?)",
                            (conversation_id, role, content, json.dumps(payload, default=str) if payload else None)).lastrowid


def list_conversations() -> list[dict]:
    with get_conn() as conn:
        return rows_to_dicts(conn.execute("""SELECT c.id, c.title, c.updated_at,
            (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
            FROM conversations c ORDER BY c.updated_at DESC, c.id DESC"""))


def get_messages(conversation_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = rows_to_dicts(conn.execute(
            "SELECT id, role, content, payload_json, created_at FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,)))
    for r in rows:
        r["payload"] = json.loads(r.pop("payload_json")) if r.get("payload_json") else None
    return rows


def delete_conversation(conversation_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
