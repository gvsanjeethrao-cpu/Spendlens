"""Traditional baseline: parse Tesseract text with `re` rules only (evaluation pipeline 1)."""
import re

from app.structure.schema import LineItemExtraction, ReceiptExtraction
from app.validation.checks import normalize_date

AMOUNT = r"[-(]?[$€£]?\s?(?:EUR\s)?(\d{1,6}(?:[.,]\d{2}))\)?"
DATE_PATTERNS = [r"\b(\d{4}-\d{2}-\d{2})\b", r"\b(\d{1,2}/\d{1,2}/\d{2,4})\b", r"\b(\d{1,2}\.\d{1,2}\.\d{4})\b"]
TIME_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
TOTAL_RE = re.compile(rf"^\s*(?:grand\s+)?total\b[^\d$€£-]*{AMOUNT}", re.I | re.M)
SUBTOTAL_RE = re.compile(rf"^\s*sub\s?-?total\b[^\d$€£-]*{AMOUNT}", re.I | re.M)
TAX_RE = re.compile(rf"^\s*(?:sales\s+)?(?:tax|tva|vat)\b[^\n]*?{AMOUNT}\s*$", re.I | re.M)
DISCOUNT_RE = re.compile(rf"^\s*[^\n]*(?:discount|off|sale|coupon)[^\n]*?-\s?[$€£]?\s?(\d+[.,]\d{{2}})\s*$", re.I | re.M)
TIP_RE = re.compile(rf"^\s*(?:tip|gratuity)\b[^\d]*{AMOUNT}", re.I | re.M)
RECEIPT_NO_RE = re.compile(r"(?:receipt|invoice|order|trans(?:action)?)\s*(?:#|no\.?|number)?\s*:?\s*([A-Z0-9][A-Z0-9-]{3,})", re.I)
ITEM_RE = re.compile(rf"^(?P<desc>[A-Za-z][^\n$€£]*?)\s+{AMOUNT}\s*$")
QTY_RE = re.compile(rf"^\s*(?P<qty>\d+(?:\.\d+)?)\s*[@x]\s*[$€£]?\s?(?P<unit>\d+[.,]\d{{2}})\s+{AMOUNT}\s*$", re.I)
PAYMENT_RE = re.compile(r"\b(visa|mastercard|amex|american express|discover|debit|cash|apple pay|credit|carte bancaire|ach)\b[^\n]*", re.I)
SKIP_WORDS = re.compile(r"\b(sub\s?total|total|tax|tva|vat|tip|change|cash|visa|mastercard|amex|debit|paid|balance|amount due|discount|sale|off)\b", re.I)


def _amt(s: str | None) -> str | None:
    return s.replace(",", ".") if s else None


def parse_receipt_text(text: str) -> ReceiptExtraction:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    vendor = next((ln for ln in lines[:3] if re.search(r"[A-Za-z]{3,}", ln)), None)  # first-line heuristic

    date = None
    for pat in DATE_PATTERNS:
        m = re.search(pat, text)
        if m:
            date = normalize_date(m.group(1).replace(".", "/"))
            if date:
                break
    tm = TIME_RE.search(text)
    m_total = TOTAL_RE.search(text)  # first printed TOTAL line (SUBTOTAL is excluded by the ^ anchor)
    sub = SUBTOTAL_RE.search(text)
    tax = TAX_RE.search(text)
    disc = DISCOUNT_RE.search(text)
    tip = TIP_RE.search(text)
    rno = RECEIPT_NO_RE.search(text)
    pay = PAYMENT_RE.search(text)

    items: list[LineItemExtraction] = []
    pending_desc = None
    for ln in lines:
        q = QTY_RE.match(ln)
        if q and pending_desc:
            items.append(LineItemExtraction(description=pending_desc, quantity=q["qty"], unit_price=_amt(q["unit"]), line_total=_amt(q.group(3))))
            pending_desc = None
            continue
        m = ITEM_RE.match(ln)
        if m and not SKIP_WORDS.search(m["desc"]):
            items.append(LineItemExtraction(description=m["desc"].strip(), quantity="1", unit_price=_amt(m.group(2)), line_total=_amt(m.group(2))))
            pending_desc = None
        elif re.fullmatch(r"[A-Za-z][A-Za-z0-9 '&.-]{2,}", ln) and not SKIP_WORDS.search(ln):
            pending_desc = ln

    currency = "EUR" if re.search(r"€|\bEUR\b", text) else ("GBP" if "£" in text else ("USD" if "$" in text else None))
    uncertain = [f for f, v in [("vendor_name", vendor), ("transaction_date", date), ("printed_total", m_total)] if v is None]
    return ReceiptExtraction(
        vendor_name=vendor, transaction_date=date, transaction_time=f"{int(tm[1]):02d}:{tm[2]}" if tm else None,
        receipt_number=rno.group(1) if rno else None, line_items=items,
        subtotal=_amt(sub.group(1)) if sub else None, tax=_amt(tax.group(1)) if tax else None,
        discounts=_amt(disc.group(1)) if disc else None, additional_charges=[],
        handwritten_tip=_amt(tip.group(1)) if tip else None, handwritten_notes=[],
        printed_total=_amt(m_total.group(1)) if m_total else None, handwritten_total=None,
        currency=currency, payment_method=pay.group(0).strip() if pay else None,
        category=None, category_confidence=0.0, uncertain_fields=uncertain, field_notes=[],
    )
