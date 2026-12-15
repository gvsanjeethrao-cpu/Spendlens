"""Deterministic financial validation (Decimal / integer cents, +/-1 cent tolerance).

Values that cannot be reconciled are *flagged*, never silently "fixed".
"""
import re
from datetime import date

from app.structure.schema import ReceiptExtraction, ValidationIssue
from app.validation.money import cents_to_str, parse_quantity, to_cents

TOLERANCE_CENTS = 1
ISO_CURRENCY = re.compile(r"^[A-Z]{3}$")


def normalize_extraction(ex: ReceiptExtraction) -> dict:
    """Convert the model's string amounts into integer cents (deterministic Python)."""
    items = []
    for li in ex.line_items:
        items.append({
            "description": li.description,
            "quantity": str(parse_quantity(li.quantity)) if parse_quantity(li.quantity) is not None else None,
            "unit_price_cents": to_cents(li.unit_price),
            "line_total_cents": to_cents(li.line_total),
            "raw": li.model_dump(),
        })
    charges = [{"label": c.label, "amount_cents": to_cents(c.amount), "raw": c.amount} for c in ex.additional_charges]
    discount = to_cents(ex.discounts)
    return {
        "vendor_name": (ex.vendor_name or "").strip() or None,
        "transaction_date": normalize_date(ex.transaction_date),
        "transaction_time": ex.transaction_time,
        "receipt_number": ex.receipt_number,
        "subtotal_cents": to_cents(ex.subtotal),
        "tax_cents": to_cents(ex.tax),
        "discount_cents": abs(discount) if discount is not None else None,
        "tip_cents": to_cents(ex.handwritten_tip),
        "printed_total_cents": to_cents(ex.printed_total),
        "handwritten_total_cents": to_cents(ex.handwritten_total),
        "currency": (ex.currency or "").upper().strip() or None,
        "payment_method": ex.payment_method,
        "category": ex.category,
        "category_confidence": ex.category_confidence,
        "line_items": items,
        "charges": charges,
        "notes": [n for n in ex.handwritten_notes if n and n.strip()],
        "raw_amounts": {
            "subtotal": ex.subtotal, "tax": ex.tax, "discounts": ex.discounts, "handwritten_tip": ex.handwritten_tip,
            "printed_total": ex.printed_total, "handwritten_total": ex.handwritten_total,
        },
    }


def normalize_date(value: str | None) -> str | None:
    """Accept YYYY-MM-DD, MM/DD/YYYY, MM/DD/YY. Return ISO string or None (never guessed)."""
    if not value:
        return None
    v = value.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", v)
    if m:
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    else:
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", v)
        if not m:
            return None
        mo, d, y = int(m[1]), int(m[2]), int(m[3])
        if y < 100:
            y += 2000
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def final_amount_cents(rec: dict) -> int | None:
    """Amount actually spent: handwritten total if present, else printed total (+ tip). None if unknown."""
    if rec.get("handwritten_total_cents") is not None:
        return rec["handwritten_total_cents"]
    if rec.get("printed_total_cents") is not None:
        return rec["printed_total_cents"] + (rec.get("tip_cents") or 0)
    return None


def _close(a: int, b: int) -> bool:
    return abs(a - b) <= TOLERANCE_CENTS


def validate_receipt(rec: dict, uncertain_fields: list[str] | None = None, field_notes: list[dict] | None = None,
                     today: date | None = None) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    today = today or date.today()
    notes = {n["field"]: n["note"] for n in (field_notes or [])}

    # 1. Missing required fields
    for field, label in [("vendor_name", "Vendor"), ("transaction_date", "Date"), ("currency", "Currency")]:
        if not rec.get(field):
            issues.append(ValidationIssue(field=field, kind="missing", message=f"{label} is missing or unreadable."))
    if rec.get("printed_total_cents") is None and rec.get("handwritten_total_cents") is None:
        issues.append(ValidationIssue(field="printed_total", kind="missing", message="No total could be read."))

    # 2. Model-reported uncertainty
    for f in uncertain_fields or []:
        issues.append(ValidationIssue(field=f, kind="uncertain", message=notes.get(f, "The model marked this field as uncertain.")))

    # 3. Amount strings the model returned that do not parse as money
    for field, raw in (rec.get("raw_amounts") or {}).items():
        if raw not in (None, "") and to_cents(raw) is None:
            issues.append(ValidationIssue(field=field, kind="uncertain", message=f"'{raw}' is not a readable amount.", extracted=raw))

    # 4. quantity x unit price vs line total
    items = rec.get("line_items") or []
    for i, li in enumerate(items):
        q = parse_quantity(li.get("quantity"))
        unit, total = li.get("unit_price_cents"), li.get("line_total_cents")
        if q is not None and unit is not None and total is not None:
            expected = int((q * unit).to_integral_value())
            if not _close(expected, total):
                issues.append(ValidationIssue(field=f"line_items[{i}]", kind="inconsistent",
                                              message=f"Quantity x unit price does not match the line total for '{li.get('description')}'.",
                                              computed=cents_to_str(expected), extracted=cents_to_str(total)))
        if total is None:
            issues.append(ValidationIssue(field=f"line_items[{i}]", kind="missing", message="Line total is missing or unreadable."))

    # 5. Sum of line totals vs subtotal (discount lines may be printed as negative items)
    subtotal = rec.get("subtotal_cents")
    discount = rec.get("discount_cents") or 0
    known = [li["line_total_cents"] for li in items if li.get("line_total_cents") is not None]
    if subtotal is not None and items:
        s = sum(known)
        if len(known) < len(items):
            issues.append(ValidationIssue(field="subtotal", kind="uncertain",
                                          message="Some line totals are unreadable, so the subtotal cannot be fully checked.",
                                          computed=cents_to_str(s), extracted=cents_to_str(subtotal)))
        elif not (_close(s, subtotal) or _close(s + discount, subtotal)):
            issues.append(ValidationIssue(field="subtotal", kind="inconsistent", message="Line items do not add up to the subtotal.",
                                          computed=cents_to_str(s), extracted=cents_to_str(subtotal)))

    # 6. subtotal - discounts + tax + charges vs printed total
    tax = rec.get("tax_cents") or 0
    charges = sum((c.get("amount_cents") or 0) for c in rec.get("charges") or [])
    tip = rec.get("tip_cents")
    printed = rec.get("printed_total_cents")
    hw_total = rec.get("handwritten_total_cents")
    if subtotal is not None:
        base = subtotal - discount + tax + charges
        if printed is not None:
            # Some receipts print the total including a printed tip/service line; accept either.
            if not (_close(base, printed) or (tip is not None and _close(base + tip, printed))):
                issues.append(ValidationIssue(field="printed_total", kind="inconsistent",
                                              message="Subtotal - discounts + tax + charges does not equal the printed total.",
                                              computed=cents_to_str(base), extracted=cents_to_str(printed)))
        elif hw_total is not None and tip is not None and not _close(base + tip, hw_total):
            issues.append(ValidationIssue(field="handwritten_total", kind="inconsistent",
                                          message="Subtotal - discounts + tax + charges + tip does not equal the handwritten total.",
                                          computed=cents_to_str(base + tip), extracted=cents_to_str(hw_total)))

    # 7. Handwritten total vs printed total + handwritten tip
    if hw_total is not None and printed is not None:
        expected = printed + (tip or 0)
        if not _close(expected, hw_total):
            issues.append(ValidationIssue(field="handwritten_total", kind="inconsistent",
                                          message="Handwritten total does not equal printed total + handwritten tip.",
                                          computed=cents_to_str(expected), extracted=cents_to_str(hw_total)))
    if tip is not None and tip < 0:
        issues.append(ValidationIssue(field="handwritten_tip", kind="inconsistent", message="Tip cannot be negative."))

    # 8. Date sanity
    d = rec.get("transaction_date")
    if d:
        try:
            parsed = date.fromisoformat(d)
            if parsed > today:
                issues.append(ValidationIssue(field="transaction_date", kind="inconsistent", message="Date is in the future.", extracted=d))
            elif parsed.year < 2000:
                issues.append(ValidationIssue(field="transaction_date", kind="uncertain", message="Date is implausibly old.", extracted=d))
        except ValueError:
            issues.append(ValidationIssue(field="transaction_date", kind="inconsistent", message="Date is not a valid calendar date.", extracted=d))

    cur = rec.get("currency")
    if cur and not ISO_CURRENCY.match(cur):
        issues.append(ValidationIssue(field="currency", kind="uncertain", message=f"'{cur}' is not an ISO 4217 code.", extracted=cur))
    return issues


def blocking_issues(issues: list[ValidationIssue]) -> list[ValidationIssue]:
    """Issues that must be resolved before a receipt can be confirmed."""
    blocking_fields = {"vendor_name", "transaction_date", "currency", "printed_total"}
    return [i for i in issues if i.kind == "missing" and i.field in blocking_fields]
