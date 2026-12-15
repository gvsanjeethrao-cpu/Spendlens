"""Part 2 of the FE524 function-calling pattern: Python implementations.

All tools are READ-ONLY, use parameterized SQL (no string-built user values), only see
CONFIRMED receipts, return JSON-serializable dicts with money as decimal strings, and always
return the `receipt_ids` of the records they used. Receipt text is neutralized and wrapped in
XML tags because it is untrusted data.
"""
from app.config import settings
from app.db.database import get_conn, rows_to_dicts
from app.db.repository import get_receipt
from app.rag import vector_store
from app.rag.sanitize import neutralize
from app.validation.money import cents_to_str, to_cents

MAX_IDS = 60


def _where(start_date=None, end_date=None, category=None, vendor=None, currency=None) -> tuple[str, list]:
    w, p = ["r.status = 'confirmed'", "r.amount_cents IS NOT NULL"], []
    if start_date:
        w.append("r.transaction_date >= ?"); p.append(start_date)
    if end_date:
        w.append("r.transaction_date <= ?"); p.append(end_date)
    if category:
        w.append("LOWER(r.category) = LOWER(?)"); p.append(category)
    if vendor:
        w.append("LOWER(r.vendor_name) LIKE ?"); p.append(f"%{vendor.lower()}%")
    if currency:
        w.append("r.currency = UPPER(?)"); p.append(currency)
    return " AND ".join(w), p


def _q(sql: str, params: list) -> list[dict]:
    with get_conn() as conn:
        return rows_to_dicts(conn.execute(sql, params))


def _ids(w: str, p: list) -> list[int]:
    return [r["id"] for r in _q(f"SELECT r.id FROM receipts r WHERE {w} ORDER BY r.transaction_date, r.id LIMIT {MAX_IDS}", p)]


def _money(rows: list[dict]) -> list[dict]:
    """Replace *_cents ints with decimal strings (the model never sees raw cents)."""
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            if k.endswith("_cents"):
                d[k.removesuffix("_cents")] = cents_to_str(v)
            elif isinstance(v, str) and k in ("vendor", "product", "description", "note"):
                d[k] = neutralize(v)
            else:
                d[k] = v
        out.append(d)
    return out


def _filters(**kw) -> dict:
    return {k: v for k, v in kw.items() if v is not None}


def get_total_expenses(start_date=None, end_date=None, category=None, vendor=None, currency=None) -> dict:
    w, p = _where(start_date, end_date, category, vendor, currency)
    rows = _q(f"""SELECT r.currency, SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count
                  FROM receipts r WHERE {w} GROUP BY r.currency ORDER BY receipt_count DESC""", p)
    return {"filters": _filters(start_date=start_date, end_date=end_date, category=category, vendor=vendor, currency=currency),
            "totals_by_currency": _money(rows), "no_matching_records": not rows, "receipt_ids": _ids(w, p)}


def get_monthly_expenses(year=None, currency=None) -> dict:
    w, p = _where(f"{year}-01-01" if year else None, f"{year}-12-31" if year else None, currency=currency)
    rows = _q(f"""SELECT substr(r.transaction_date, 1, 7) AS month, r.currency, SUM(r.amount_cents) AS total_cents,
                  COUNT(*) AS receipt_count FROM receipts r WHERE {w} AND r.transaction_date IS NOT NULL
                  GROUP BY month, r.currency ORDER BY month""", p)
    return {"filters": _filters(year=year, currency=currency), "rows": _money(rows), "no_matching_records": not rows,
            "receipt_ids": _ids(w, p)}


def get_expenses_by_category(start_date=None, end_date=None, currency=None) -> dict:
    w, p = _where(start_date, end_date, currency=currency)
    rows = _q(f"""SELECT COALESCE(r.category, 'Uncategorized') AS category, r.currency, SUM(r.amount_cents) AS total_cents,
                  COUNT(*) AS receipt_count FROM receipts r WHERE {w} GROUP BY category, r.currency ORDER BY total_cents DESC""", p)
    return {"filters": _filters(start_date=start_date, end_date=end_date, currency=currency), "rows": _money(rows),
            "no_matching_records": not rows, "receipt_ids": _ids(w, p)}


def get_expenses_by_vendor(start_date=None, end_date=None, category=None, limit=None) -> dict:
    w, p = _where(start_date, end_date, category)
    rows = _q(f"""SELECT r.vendor_name AS vendor, r.currency, SUM(r.amount_cents) AS total_cents, COUNT(*) AS visit_count,
                  MAX(r.transaction_date) AS last_visit FROM receipts r WHERE {w} GROUP BY r.vendor_name, r.currency
                  ORDER BY visit_count DESC, total_cents DESC LIMIT ?""", p + [limit or 10])
    return {"filters": _filters(start_date=start_date, end_date=end_date, category=category),
            "rows": _money(rows), "sorted_by": "visit_count, then total", "no_matching_records": not rows, "receipt_ids": _ids(w, p)}


def get_receipt_details(receipt_id: int) -> dict:
    r = get_receipt(receipt_id)
    if not r or r["status"] != "confirmed":
        return {"error": f"No confirmed receipt with id {receipt_id}.", "no_matching_records": True, "receipt_ids": []}
    items = [{"description": li["description"], "quantity": li["quantity"], "unit_price_cents": li["unit_price_cents"],
              "line_total_cents": li["line_total_cents"]} for li in r["line_items"]]
    text = "\n".join([f"- {li['description']}" for li in r["line_items"] if li.get("description")] +
                     [f"note: {n}" for n in r["handwritten_notes"]])
    return {
        "receipt_id": r["id"], "vendor": neutralize(r["vendor_name"]), "date": r["transaction_date"], "time": r["transaction_time"],
        "category": r["category"], "currency": r["currency"], "payment_method": r["payment_method"],
        "subtotal": r["subtotal"], "tax": r["tax"], "discount": r["discount"], "tip": r["tip"],
        "printed_total": r["printed_total"], "handwritten_total": r["handwritten_total"], "amount": r["amount"],
        "line_items": _money(items),
        "additional_charges": [{"label": neutralize(c["label"]), "amount": c["amount"]} for c in r["additional_charges"]],
        "receipt_text": f'<receipt_data id="receipt-{r["id"]}">\n{neutralize(text)}\n</receipt_data>',
        "no_matching_records": False, "receipt_ids": [r["id"]],
    }


def search_receipts(vendor=None, category=None, min_amount=None, max_amount=None, start_date=None, end_date=None,
                    has_notes=None, limit=None) -> dict:
    w, p = _where(start_date, end_date, category, vendor)
    if min_amount is not None:
        w += " AND r.amount_cents >= ?"; p.append(to_cents(min_amount))
    if max_amount is not None:
        w += " AND r.amount_cents <= ?"; p.append(to_cents(max_amount))
    if has_notes is True:
        w += " AND EXISTS (SELECT 1 FROM handwritten_notes hn WHERE hn.receipt_id = r.id)"
    elif has_notes is False:
        w += " AND NOT EXISTS (SELECT 1 FROM handwritten_notes hn WHERE hn.receipt_id = r.id)"
    rows = _q(f"""SELECT r.id AS receipt_id, r.vendor_name AS vendor, r.transaction_date AS date, r.category, r.currency,
                  r.amount_cents, (SELECT group_concat(hn.text, ' | ') FROM handwritten_notes hn WHERE hn.receipt_id = r.id) AS note
                  FROM receipts r WHERE {w} ORDER BY r.transaction_date DESC, r.id DESC LIMIT ?""", p + [limit or 20])
    count = _q(f"SELECT COUNT(*) AS n FROM receipts r WHERE {w}", p)[0]["n"]
    for r in rows:
        if r["note"]:
            r["note"] = f"<handwritten_note>{neutralize(r['note'])}</handwritten_note>"
    return {"matching_receipt_count": count, "rows": _money(rows), "no_matching_records": not rows,
            "receipt_ids": [r["receipt_id"] for r in rows]}


def search_products(query=None, vendor=None, limit=None) -> dict:
    limit = limit or 30
    w, p = _where(vendor=vendor)
    like = ""
    if query:
        like = " AND LOWER(li.description) LIKE ?"
        p = p + [f"%{query.lower()}%"]
    rows = _q(f"""SELECT li.description AS product, li.quantity, li.line_total_cents, r.id AS receipt_id, r.vendor_name AS vendor,
                  r.transaction_date AS date, r.currency FROM line_items li JOIN receipts r ON r.id = li.receipt_id
                  WHERE {w}{like} AND li.description IS NOT NULL ORDER BY r.transaction_date DESC, li.position LIMIT ?""", p + [limit])
    semantic = []
    if query:  # vector search catches synonyms ('dairy' -> milk, yogurt) that LIKE misses
        where = vector_store.build_where(chunk_type="line_items")
        for h in vector_store.query(query, k=5, where=where):
            if vendor and vendor.lower() not in h.metadata.get("vendor", "").lower():
                continue
            semantic.append({"receipt_id": h.receipt_id, "similarity": round(h.similarity, 3),
                             "text": f'<retrieved_knowledge id="{h.chunk_id}">\n{h.document}\n</retrieved_knowledge>'})
    ids = sorted({r["receipt_id"] for r in rows} | {s["receipt_id"] for s in semantic})
    return {"filters": _filters(query=query, vendor=vendor), "exact_matches": _money(rows), "semantic_matches": semantic,
            "no_matching_records": not rows and not semantic, "receipt_ids": ids}


def similarity_search(query: str, k=None, category=None, vendor=None, start_date=None, end_date=None) -> dict:
    k = k or 6
    where = vector_store.build_where(category=category, start_date=start_date, end_date=end_date)
    hits = vector_store.query(query, k=k * 2 if vendor else k, where=where)
    if vendor:
        hits = [h for h in hits if vendor.lower() in h.metadata.get("vendor", "").lower()][:k]
    results = [{"receipt_id": h.receipt_id, "chunk_type": h.metadata.get("chunk_type"), "vendor": h.metadata.get("vendor"),
                "date": h.metadata.get("date_iso"), "similarity": round(h.similarity, 3)} for h in hits]
    return {"query": query, "results": results, "context": vector_store.retrieved_knowledge_context(hits, settings.retrieved_context_tokens),
            "no_matching_records": not hits, "receipt_ids": sorted({h.receipt_id for h in hits}),
            "note": "Similarity scores rank relevance; they are not evidence that a receipt matches. Check the text."}


def get_tip_summary(start_date=None, end_date=None) -> dict:
    w, p = _where(start_date, end_date)
    w += " AND r.tip_cents IS NOT NULL AND r.tip_cents > 0"
    rows = _q(f"""SELECT r.currency, SUM(r.tip_cents) AS total_tip_cents, CAST(ROUND(AVG(r.tip_cents)) AS INTEGER) AS average_tip_cents,
                  COUNT(*) AS tipped_receipt_count FROM receipts r WHERE {w} GROUP BY r.currency""", p)
    return {"filters": _filters(start_date=start_date, end_date=end_date), "tips_by_currency": _money(rows),
            "no_matching_records": not rows, "receipt_ids": _ids(w, p)}


def compare_spending_periods(period_a_start: str, period_a_end: str, period_b_start: str, period_b_end: str, group_by=None) -> dict:
    def period(start, end):
        w, p = _where(start, end)
        if group_by in ("category", "vendor"):
            col = "COALESCE(r.category, 'Uncategorized')" if group_by == "category" else "r.vendor_name"
            rows = _q(f"""SELECT {col} AS grp, r.currency, SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count
                          FROM receipts r WHERE {w} GROUP BY grp, r.currency""", p)
        else:
            rows = _q(f"""SELECT 'total' AS grp, r.currency, SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count
                          FROM receipts r WHERE {w} GROUP BY r.currency""", p)
        return {(r["grp"], r["currency"]): r for r in rows}, _ids(w, p)

    a, a_ids = period(period_a_start, period_a_end)
    b, b_ids = period(period_b_start, period_b_end)
    rows = []
    for key in sorted(set(a) | set(b), key=lambda k: (k[1] or "", str(k[0]))):
        ca = a.get(key, {}).get("total_cents") or 0
        cb = b.get(key, {}).get("total_cents") or 0
        pct = round((cb - ca) / ca * 100, 1) if ca else None
        rows.append({"group": key[0], "currency": key[1], "period_a_total": cents_to_str(ca), "period_b_total": cents_to_str(cb),
                     "period_a_receipts": a.get(key, {}).get("receipt_count", 0), "period_b_receipts": b.get(key, {}).get("receipt_count", 0),
                     "difference_b_minus_a": cents_to_str(cb - ca), "percent_change": pct})
    return {"period_a": {"start": period_a_start, "end": period_a_end}, "period_b": {"start": period_b_start, "end": period_b_end},
            "group_by": group_by or "total", "rows": rows, "no_matching_records": not rows,
            "receipt_ids": sorted(set(a_ids) | set(b_ids))}


def get_largest_expenses(n=None, start_date=None, end_date=None, category=None) -> dict:
    w, p = _where(start_date, end_date, category)
    rows = _q(f"""SELECT r.id AS receipt_id, r.vendor_name AS vendor, r.transaction_date AS date, r.category, r.currency, r.amount_cents
                  FROM receipts r WHERE {w} ORDER BY r.amount_cents DESC, r.id LIMIT ?""", p + [n or 5])
    return {"filters": _filters(start_date=start_date, end_date=end_date, category=category), "rows": _money(rows),
            "note": "Amounts in different currencies are not converted; compare within one currency.",
            "no_matching_records": not rows, "receipt_ids": [r["receipt_id"] for r in rows]}
