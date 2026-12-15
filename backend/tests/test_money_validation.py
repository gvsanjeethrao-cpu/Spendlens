from datetime import date
from decimal import Decimal

from app.structure.schema import LineItemExtraction, ReceiptExtraction
from app.validation.checks import final_amount_cents, normalize_date, normalize_extraction, validate_receipt
from app.validation.money import cents_to_str, format_money, parse_decimal, to_cents


def test_to_cents_parses_printed_formats():
    assert to_cents("12.34") == 1234
    assert to_cents("$1,234.50") == 123450
    assert to_cents("EUR 6,50") == 650
    assert to_cents("(3.00)") == -300
    assert to_cents("-17.18") == -1718
    assert to_cents("0.005") == 1          # half-up rounding to the cent
    assert to_cents(None) is None and to_cents("n/a") is None


def test_decimal_round_trip_has_no_float_error():
    assert parse_decimal("0.1") + parse_decimal("0.2") == Decimal("0.3")
    assert cents_to_str(1373) == "13.73" and cents_to_str(-5) == "-0.05"
    assert format_money(123456, "USD") == "$1,234.56"


def test_normalize_date_formats_and_invalid():
    assert normalize_date("11/14/2026") == "2026-11-14"
    assert normalize_date("2026-02-30") is None
    assert normalize_date("garbage") is None


def _extraction(**kw) -> ReceiptExtraction:
    base = dict(vendor_name="Cafe", transaction_date="2026-11-14", transaction_time=None, receipt_number=None,
                line_items=[LineItemExtraction(description="Latte", quantity="1", unit_price="6.25", line_total="6.25"),
                            LineItemExtraction(description="Croissant", quantity="1", unit_price="4.75", line_total="4.75")],
                subtotal="11.00", tax="0.73", discounts=None, additional_charges=[], handwritten_tip="2.00",
                handwritten_notes=[], printed_total="11.73", handwritten_total="13.73", currency="USD", payment_method=None,
                category="Food & Dining", category_confidence=0.9, uncertain_fields=[], field_notes=[])
    base.update(kw)
    return ReceiptExtraction(**base)


TODAY = date(2026, 12, 13)


def test_consistent_receipt_has_no_issues_and_uses_handwritten_total():
    rec = normalize_extraction(_extraction())
    assert validate_receipt(rec, today=TODAY) == []
    assert final_amount_cents(rec) == 1373


def test_one_cent_rounding_is_tolerated_but_larger_mismatch_flagged():
    assert validate_receipt(normalize_extraction(_extraction(printed_total="11.74", handwritten_total="13.74")), today=TODAY) == []
    issues = validate_receipt(normalize_extraction(_extraction(printed_total="11.90")), today=TODAY)
    fields = {(i.field, i.kind) for i in issues}
    assert ("printed_total", "inconsistent") in fields
    bad = next(i for i in issues if i.field == "printed_total")
    assert bad.computed == "11.73" and bad.extracted == "11.90"


def test_handwritten_total_must_equal_printed_plus_tip():
    issues = validate_receipt(normalize_extraction(_extraction(handwritten_total="14.73")), today=TODAY)
    assert any(i.field == "handwritten_total" and i.kind == "inconsistent" for i in issues)


def test_line_item_quantity_times_unit_price():
    ex = _extraction(line_items=[LineItemExtraction(description="Tee", quantity="3", unit_price="12.00", line_total="30.00")],
                     subtotal="30.00", tax=None, printed_total="30.00", handwritten_tip=None, handwritten_total=None)
    issues = validate_receipt(normalize_extraction(ex), today=TODAY)
    li = next(i for i in issues if i.field == "line_items[0]")
    assert li.kind == "inconsistent" and li.computed == "36.00"


def test_discount_reconciles_subtotal_to_total():
    ex = _extraction(line_items=[LineItemExtraction(description="Coat", quantity="1", unit_price="85.90", line_total="85.90")],
                     subtotal="85.90", discounts="17.18", tax=None, printed_total="68.72", handwritten_tip=None, handwritten_total=None)
    assert validate_receipt(normalize_extraction(ex), today=TODAY) == []


def test_missing_values_are_flagged_never_filled():
    ex = _extraction(vendor_name=None, transaction_date=None, printed_total=None, handwritten_total=None,
                     uncertain_fields=["transaction_date"], field_notes=[])
    rec = normalize_extraction(ex)
    issues = validate_receipt(rec, ex.uncertain_fields, today=TODAY)
    kinds = {(i.field, i.kind) for i in issues}
    assert ("vendor_name", "missing") in kinds and ("transaction_date", "missing") in kinds and ("printed_total", "missing") in kinds
    assert ("transaction_date", "uncertain") in kinds
    assert rec["vendor_name"] is None and rec["printed_total_cents"] is None


def test_future_date_flagged():
    issues = validate_receipt(normalize_extraction(_extraction(transaction_date="2027-01-05")), today=TODAY)
    assert any(i.field == "transaction_date" and i.kind == "inconsistent" for i in issues)
