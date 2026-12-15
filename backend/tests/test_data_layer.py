"""Duplicate detection, SQL analytics, and SQLite <-> Chroma synchronization."""
from datetime import date

from conftest import make_receipt

from app import receipts_service as svc
from app.analytics import metrics
from app.db import repository as repo
from app.rag import vector_store
from app.structure.schema import ReceiptUpdate
from app.validation.duplicates import find_exact_duplicates, find_fuzzy_duplicates, sha256_bytes


# ------------------------------------------------------------------ duplicates

def test_exact_duplicate_by_sha256():
    h = sha256_bytes(b"receipt-bytes")
    rid = make_receipt(file_hash=h)
    assert [d.receipt_id for d in find_exact_duplicates(h)] == [rid]
    assert find_exact_duplicates(sha256_bytes(b"other")) == []


def test_fuzzy_duplicate_vendor_date_total():
    rid = make_receipt(vendor="TRADER JOE'S #552", date="2026-11-10", items=(("Bananas", "1", 1999),))
    matches = find_fuzzy_duplicates("Trader Joes", "2026-11-10", 1999)
    assert [m.receipt_id for m in matches] == [rid] and matches[0].kind == "fuzzy"
    assert find_fuzzy_duplicates("Trader Joes", "2026-11-11", 1999) == []       # different date
    assert find_fuzzy_duplicates("Whole Foods", "2026-11-10", 1999) == []       # different vendor


def test_fuzzy_duplicate_respects_receipt_number():
    make_receipt(vendor="Costco", date="2026-11-01", items=(("Eggs", "1", 949),), receipt_number="A1")
    assert find_fuzzy_duplicates("Costco", "2026-11-01", 949, "A1")
    assert find_fuzzy_duplicates("Costco", "2026-11-01", 949, "B2") == []


# ------------------------------------------------------------------ analytics

def test_sql_analytics_totals_per_currency_and_excludes_pending():
    make_receipt(vendor="A", date="2026-11-02", items=(("x", "1", 1000),), category="Groceries")
    make_receipt(vendor="B", date="2026-11-05", items=(("y", "2", 250),), tax=50, category="Food & Dining", tip=100)
    make_receipt(vendor="Cafe de Flore", date="2026-11-06", items=(("cafe", "1", 650),), currency="EUR", category="Travel")
    make_receipt(vendor="Pending", date="2026-11-07", items=(("z", "1", 99999),), status="pending")

    totals = {r["currency"]: r for r in metrics.currency_totals(metrics.Filters())}
    assert totals["USD"]["total_cents"] == 1000 + 550 + 100 and totals["USD"]["receipt_count"] == 2
    assert totals["EUR"]["total_cents"] == 650           # never summed with USD
    assert totals["USD"]["total"] == "16.50"

    cats = {(r["category"], r["currency"]): r["total_cents"] for r in metrics.by_category(metrics.Filters())}
    assert cats[("Food & Dining", "USD")] == 650
    tips = metrics.tips(metrics.Filters(currency="USD"))
    assert tips[0]["total_tip_cents"] == 100 and tips[0]["tipped_receipt_count"] == 1
    assert metrics.currency_totals(metrics.Filters(start_date="2026-11-03", end_date="2026-11-30", currency="USD"))[0]["total_cents"] == 650


def test_dashboard_month_over_month_uses_server_date():
    make_receipt(date="2026-11-15", items=(("x", "1", 1000),))
    make_receipt(date="2026-12-02", items=(("y", "1", 400),))
    d = metrics.dashboard(metrics.Filters(), today=date(2026, 12, 13))
    assert d["this_month"]["total_cents"] == 400
    assert d["month_over_month"]["previous"]["totals"][0]["total_cents"] == 1000


# ------------------------------------------------------------------ Chroma sync

def _chunk_ids(rid: int) -> list[str]:
    return sorted(vector_store.get_collection().get(where={"receipt_id": rid})["ids"])


def test_confirm_edit_delete_keep_chroma_in_sync():
    rid = make_receipt(vendor="Blue Bottle", status="pending", items=(("Oat Latte", "1", 625),), notes=("Client meeting",))
    assert _chunk_ids(rid) == []                                   # pending receipts are never embedded

    svc.confirm_receipt(rid)
    assert _chunk_ids(rid) == [f"receipt-{rid}-items-0", f"receipt-{rid}-note-0", f"receipt-{rid}-summary"]

    r = repo.get_receipt(rid)
    upd = ReceiptUpdate(vendor_name="Blue Bottle Coffee", transaction_date=r["transaction_date"], currency="USD",
                        printed_total="6.25", subtotal="6.25", category="Food & Dining",
                        line_items=[{"description": "Oat Latte", "quantity": "1", "unit_price": "6.25", "line_total": "6.25"}],
                        handwritten_notes=[])
    svc.update_receipt(rid, upd)
    assert _chunk_ids(rid) == [f"receipt-{rid}-items-0", f"receipt-{rid}-summary"]  # stale note chunk removed
    summary = vector_store.get_collection().get(ids=[f"receipt-{rid}-summary"], include=["documents", "metadatas"])
    assert "Blue Bottle Coffee" in summary["documents"][0] and summary["metadatas"][0]["date"] == 20261110

    svc.delete_receipt(rid)
    assert _chunk_ids(rid) == [] and repo.get_receipt(rid) is None


def test_rebuild_index_reembeds_only_confirmed():
    a = make_receipt(vendor="A")
    make_receipt(vendor="B", status="pending")
    out = svc.rebuild_index()
    assert out["receipts"] == 1 and _chunk_ids(a)


def test_confirm_blocked_when_total_missing():
    rid = make_receipt(status="pending")
    from app.db.database import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE receipts SET printed_total_cents = NULL, handwritten_total_cents = NULL WHERE id = ?", (rid,))
    try:
        svc.confirm_receipt(rid)
        raise AssertionError("should not confirm")
    except svc.ServiceError as e:
        assert "total" in str(e).lower()
