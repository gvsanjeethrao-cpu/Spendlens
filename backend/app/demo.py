"""Clearly labeled demonstration data (is_demo = 1). Loadable and removable from Settings.

Demo receipts are synthetic structured records (no original image). Amounts are computed
deterministically from their line items so every analytic stays internally consistent.
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from app.db import repository as repo
from app.db.database import get_conn
from app.rag import vector_store
from app.validation.checks import final_amount_cents

CATALOG = {
    "Groceries": [("Whole Foods Market", [("Organic Spinach", "3.99"), ("Salmon Fillet", "14.99"), ("Almond Milk", "3.49"), ("Avocados 4ct", "5.99"), ("Quinoa", "6.49")]),
                  ("Trader Joe's", [("Mandarin Orange Chicken", "4.99"), ("Everything Bagel Seasoning", "2.29"), ("Bananas", "0.99"), ("Greek Yogurt", "1.29"), ("Cold Brew Coffee", "6.99")]),
                  ("Costco Wholesale", [("Kirkland Paper Towels", "21.99"), ("Rotisserie Chicken", "4.99"), ("Organic Eggs 24ct", "9.49"), ("Kirkland Olive Oil 2L", "17.99"), ("Blueberries 2lb", "8.99")])],
    "Food & Dining": [("Luca's Trattoria", [("Margherita Pizza", "16.00"), ("Rigatoni Vodka", "19.00"), ("Tiramisu", "9.00"), ("Glass of Chianti", "12.00")]),
                      ("Sweetgreen", [("Harvest Bowl", "14.25"), ("Kale Caesar", "12.95"), ("Lemonade", "3.95")]),
                      ("Blue Bottle Cafe", [("Oat Latte", "6.25"), ("Almond Croissant", "4.75"), ("Drip Coffee", "3.50")]),
                      ("Harbor Grill", [("Grilled Salmon", "27.00"), ("Ribeye Steak", "34.00"), ("Truffle Fries", "9.00")])],
    "Clothing": [("Uniqlo", [("Ultra Light Down Jacket", "69.90"), ("Heattech Crew Neck", "14.90"), ("Selvedge Jeans", "49.90")]),
                 ("Nike", [("Pegasus Running Shoes", "130.00"), ("Dri-FIT Tee", "35.00")])],
    "Transportation": [("Shell", [("Regular Unleaded", "41.20")]), ("NJ Transit", [("Monthly Pass Zone 3", "112.00")]), ("Uber", [("Trip to Newark Airport", "38.60")])],
    "Entertainment": [("AMC Theatres", [("Adult Ticket", "15.99"), ("Large Popcorn", "9.49")]), ("Spotify", [("Premium Monthly", "11.99")])],
    "Healthcare": [("CVS Pharmacy", [("Ibuprofen 200mg", "8.99"), ("Vitamin D3", "12.49"), ("Bandages", "5.29")])],
    "Utilities": [("PSE&G", [("Electric & Gas Service", "96.40")]), ("Verizon", [("Wireless Plan", "75.00")])],
    "Personal Care": [("Supercuts", [("Haircut", "28.00")])],
    "Education": [("Stevens Campus Store", [("Financial Modeling Text", "64.95"), ("Graph Notebook", "4.50")])],
    "Shopping": [("Target", [("Desk Lamp", "24.99"), ("Storage Bins", "15.99"), ("HDMI Cable", "12.99")])],
}
WEIGHTS = {"Groceries": 10, "Food & Dining": 12, "Clothing": 2, "Transportation": 5, "Entertainment": 2, "Healthcare": 2,
           "Utilities": 2, "Personal Care": 1, "Education": 1, "Shopping": 2}
NOTES = ["Team lunch - expense to project Atlas", "Split with Sam", "Birthday dinner for Maya", "Client meeting - Acme",
         "Reimbursable - conference"]
PAYMENTS = ["VISA ****4421", "MASTERCARD ****1180", "AMEX ****3007", "APPLE PAY", "DEBIT"]
TAX = {"Groceries": Decimal("0"), "Clothing": Decimal("0"), "Utilities": Decimal("0.07"), "Transportation": Decimal("0")}


def _cents(s: str) -> int:
    return int(Decimal(s) * 100)


def load_demo_data(n: int = 70, today: date | None = None, embed: bool = True) -> dict:
    today = today or date.today()
    rnd = random.Random(524)
    cats = [c for c in WEIGHTS for _ in range(WEIGHTS[c])]
    created = []
    for i in range(n):
        cat = rnd.choice(cats)
        vendor, items = rnd.choice(CATALOG[cat])
        picked = rnd.sample(items, k=rnd.randint(1, min(4, len(items))))
        line_items = []
        for name, price in picked:
            q = rnd.choice([1, 1, 1, 2]) if cat in ("Groceries", "Food & Dining") else 1
            line_items.append({"description": name, "quantity": str(q), "unit_price_cents": _cents(price), "line_total_cents": _cents(price) * q})
        subtotal = sum(li["line_total_cents"] for li in line_items)
        tax_rate = TAX.get(cat, Decimal("0.06625"))
        tax = int((Decimal(subtotal) * tax_rate).quantize(Decimal("1")))
        printed = subtotal + tax
        tip = hw_total = None
        notes = []
        if cat == "Food & Dining" and vendor not in ("Blue Bottle Cafe", "Sweetgreen") or (vendor == "Blue Bottle Cafe" and rnd.random() < .5):
            tip = int(Decimal(printed) * Decimal(rnd.choice(["0.15", "0.18", "0.20", "0.22"])) / 100) * 100 or 100
            hw_total = printed + tip
        if cat == "Food & Dining" and rnd.random() < 0.18:
            notes = [rnd.choice(NOTES)]
        d = today - timedelta(days=int(rnd.triangular(0, 200, 20)))
        rec = {"vendor_name": vendor, "transaction_date": d.isoformat(), "transaction_time": f"{rnd.randint(8, 21):02d}:{rnd.randint(0, 59):02d}",
               "receipt_number": f"D{1000 + i}", "currency": "USD", "subtotal_cents": subtotal, "tax_cents": tax, "discount_cents": None,
               "tip_cents": tip, "printed_total_cents": printed, "handwritten_total_cents": hw_total, "payment_method": rnd.choice(PAYMENTS),
               "category": cat, "category_confidence": 1.0, "line_items": line_items, "charges": [], "notes": notes}
        created.append(rec)
    # A short trip abroad, recorded in EUR (kept separate from USD everywhere).
    trip = today - timedelta(days=75)
    for j, (vendor, item, price) in enumerate([("Cafe de Flore", "Cafe Creme", "6.50"), ("Hotel Lutetia", "Room night", "289.00"),
                                                ("RATP Metro", "Navigo Week Pass", "30.75")]):
        c = _cents(price)
        cat = {"Hotel Lutetia": "Travel", "RATP Metro": "Transportation"}.get(vendor, "Food & Dining")
        created.append({"vendor_name": vendor, "transaction_date": (trip + timedelta(days=j)).isoformat(), "transaction_time": "12:00",
                        "receipt_number": f"EU{j}", "currency": "EUR", "subtotal_cents": c, "tax_cents": 0, "discount_cents": None,
                        "tip_cents": None, "printed_total_cents": c, "handwritten_total_cents": None, "payment_method": "VISA ****4421",
                        "category": cat, "category_confidence": 1.0,
                        "line_items": [{"description": item, "quantity": "1", "unit_price_cents": c, "line_total_cents": c}],
                        "charges": [], "notes": []})
    ids = []
    with get_conn() as conn:
        for rec in created:
            rid = repo.insert_receipt(conn, file_hash=None, file_path=None, file_name=None, mime_type=None, is_demo=True, status="confirmed")
            repo.write_record(conn, rid, rec, final_amount_cents(rec))
            repo.set_processing_fields(conn, rid, validation_json="[]", duplicate_json="[]",
                                       processing_json='{"notes": ["Demo record: synthetic data, no original image."]}')
            conn.execute("UPDATE receipts SET confirmed_at = datetime('now') WHERE id = ?", (rid,))
            ids.append(rid)
    chunks = 0
    if embed:
        for rid in ids:
            chunks += vector_store.upsert_receipt(repo.get_receipt(rid))
    return {"receipts": len(ids), "chunks": chunks}


def clear_demo_data() -> dict:
    with get_conn() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM receipts WHERE is_demo = 1")]
    for rid in ids:
        vector_store.delete_receipt(rid)
    with get_conn() as conn:
        conn.execute("DELETE FROM receipts WHERE is_demo = 1")
    return {"deleted": len(ids)}


def has_demo_data() -> bool:
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM receipts WHERE is_demo = 1 LIMIT 1").fetchone() is not None
