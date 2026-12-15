"""Dashboard metrics: SQL over CONFIRMED receipts + deterministic Python. Never summed across currencies."""
from dataclasses import dataclass
from datetime import date, timedelta

from app.db.database import get_conn, rows_to_dicts
from app.validation.money import cents_to_str


@dataclass
class Filters:
    start_date: str | None = None
    end_date: str | None = None
    category: str | None = None
    vendor: str | None = None
    currency: str | None = None

    def where(self, alias: str = "r") -> tuple[str, list]:
        w, p = [f"{alias}.status = 'confirmed'", f"{alias}.amount_cents IS NOT NULL"], []
        if self.start_date:
            w.append(f"{alias}.transaction_date >= ?"); p.append(self.start_date)
        if self.end_date:
            w.append(f"{alias}.transaction_date <= ?"); p.append(self.end_date)
        if self.category:
            w.append(f"{alias}.category = ?"); p.append(self.category)
        if self.vendor:
            w.append(f"{alias}.vendor_name = ?"); p.append(self.vendor)
        if self.currency:
            w.append(f"{alias}.currency = ?"); p.append(self.currency)
        return " AND ".join(w), p


def _q(sql: str, params: list) -> list[dict]:
    with get_conn() as conn:
        return rows_to_dicts(conn.execute(sql, params))


def money_rows(rows: list[dict]) -> list[dict]:
    """Add decimal-string versions of every *_cents column (for display / tool output)."""
    for r in rows:
        for k in list(r.keys()):
            if k.endswith("_cents"):
                r[k.removesuffix("_cents")] = cents_to_str(r[k])
    return rows


def currency_totals(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count,
        CAST(ROUND(AVG(r.amount_cents)) AS INTEGER) AS average_cents, MAX(r.amount_cents) AS max_cents
        FROM receipts r WHERE {w} GROUP BY r.currency ORDER BY receipt_count DESC""", p))


def monthly(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, substr(r.transaction_date, 1, 7) AS month, SUM(r.amount_cents) AS total_cents,
        COUNT(*) AS receipt_count FROM receipts r WHERE {w} AND r.transaction_date IS NOT NULL
        GROUP BY r.currency, month ORDER BY month""", p))


def by_category(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, COALESCE(r.category, 'Uncategorized') AS category, SUM(r.amount_cents) AS total_cents,
        COUNT(*) AS receipt_count FROM receipts r WHERE {w} GROUP BY r.currency, category ORDER BY total_cents DESC""", p))


def by_vendor(f: Filters, limit: int = 10) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, r.vendor_name AS vendor, SUM(r.amount_cents) AS total_cents, COUNT(*) AS visit_count,
        MAX(r.transaction_date) AS last_visit FROM receipts r WHERE {w} GROUP BY r.currency, r.vendor_name
        ORDER BY total_cents DESC LIMIT ?""", p + [limit]))


def daily(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, r.transaction_date AS date, SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count,
        CAST(strftime('%w', r.transaction_date) AS INTEGER) AS weekday, strftime('%Y-W%W', r.transaction_date) AS week
        FROM receipts r WHERE {w} AND r.transaction_date IS NOT NULL GROUP BY r.currency, r.transaction_date ORDER BY date""", p))


def weekday_pattern(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, CAST(strftime('%w', r.transaction_date) AS INTEGER) AS weekday,
        SUM(r.amount_cents) AS total_cents, COUNT(*) AS receipt_count FROM receipts r
        WHERE {w} AND r.transaction_date IS NOT NULL GROUP BY r.currency, weekday ORDER BY weekday""", p))


def largest(f: Filters, n: int = 10) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.id AS receipt_id, r.vendor_name AS vendor, r.transaction_date AS date, r.category, r.currency,
        r.amount_cents FROM receipts r WHERE {w} ORDER BY r.amount_cents DESC, r.id LIMIT ?""", p + [n]))


def recent(f: Filters, n: int = 8) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.id AS receipt_id, r.vendor_name AS vendor, r.transaction_date AS date, r.category, r.currency,
        r.amount_cents, r.payment_method FROM receipts r WHERE {w}
        ORDER BY r.transaction_date DESC, r.id DESC LIMIT ?""", p + [n]))


def tips(f: Filters) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT r.currency, SUM(r.tip_cents) AS total_tip_cents, CAST(ROUND(AVG(r.tip_cents)) AS INTEGER) AS average_tip_cents,
        COUNT(*) AS tipped_receipt_count FROM receipts r WHERE {w} AND r.tip_cents IS NOT NULL AND r.tip_cents > 0
        GROUP BY r.currency""", p))


def top_products(f: Filters, n: int = 10) -> list[dict]:
    w, p = f.where()
    return money_rows(_q(f"""SELECT MIN(li.description) AS product, COUNT(*) AS purchase_count, COUNT(DISTINCT r.id) AS receipt_count,
        SUM(li.line_total_cents) AS total_cents, r.currency FROM line_items li JOIN receipts r ON r.id = li.receipt_id
        WHERE {w} AND li.description IS NOT NULL GROUP BY LOWER(TRIM(li.description)), r.currency
        ORDER BY purchase_count DESC, total_cents DESC LIMIT ?""", p + [n]))


def month_over_month(f: Filters, today: date | None = None) -> dict:
    """This month vs last month by category (per currency), using the server's current date."""
    today = today or date.today()
    this_start = today.replace(day=1)
    last_end = this_start - timedelta(days=1)
    last_start = last_end.replace(day=1)
    a = Filters(last_start.isoformat(), last_end.isoformat(), f.category, f.vendor, f.currency)
    b = Filters(this_start.isoformat(), today.isoformat(), f.category, f.vendor, f.currency)
    return {"previous": {"start": a.start_date, "end": a.end_date, "rows": by_category(a), "totals": currency_totals(a)},
            "current": {"start": b.start_date, "end": b.end_date, "rows": by_category(b), "totals": currency_totals(b)}}


def available_currencies() -> list[str]:
    return [r["currency"] for r in _q("""SELECT currency, COUNT(*) AS n FROM receipts WHERE status = 'confirmed'
        AND currency IS NOT NULL GROUP BY currency ORDER BY n DESC""", [])]


def filter_options() -> dict:
    return {
        "vendors": [r["vendor_name"] for r in _q("""SELECT vendor_name, COUNT(*) AS n FROM receipts WHERE status='confirmed'
            AND vendor_name IS NOT NULL GROUP BY vendor_name ORDER BY n DESC, vendor_name""", [])],
        "currencies": available_currencies(),
        "date_range": _q("SELECT MIN(transaction_date) AS min, MAX(transaction_date) AS max FROM receipts WHERE status='confirmed'", [])[0],
    }


def dashboard(f: Filters, today: date | None = None) -> dict:
    """Everything the Overview/Analytics pages need, for one currency at a time (others listed separately)."""
    today = today or date.today()
    currencies = available_currencies()
    currency = f.currency or (currencies[0] if currencies else "USD")
    fc = Filters(f.start_date, f.end_date, f.category, f.vendor, currency)
    month_start = today.replace(day=1).isoformat()
    year_start = today.replace(month=1, day=1).isoformat()
    this_month = currency_totals(Filters(month_start, today.isoformat(), f.category, f.vendor, currency))
    this_year = currency_totals(Filters(year_start, today.isoformat(), f.category, f.vendor, currency))
    all_currency_totals = currency_totals(Filters(f.start_date, f.end_date, f.category, f.vendor, None))
    return {
        "currency": currency,
        "available_currencies": currencies,
        "other_currency_totals": [t for t in all_currency_totals if t["currency"] != currency],
        "totals": (currency_totals(fc) or [None])[0],
        "this_month": (this_month or [None])[0],
        "this_year": (this_year or [None])[0],
        "monthly": monthly(fc),
        "by_category": by_category(fc),
        "by_vendor": by_vendor(fc, 10),
        "daily": daily(fc),
        "weekday": weekday_pattern(fc),
        "largest": largest(fc, 8),
        "recent": recent(fc, 8),
        "tips": (tips(fc) or [None])[0],
        "top_products": top_products(fc, 10),
        "month_over_month": month_over_month(fc, today),
        "as_of": today.isoformat(),
    }
