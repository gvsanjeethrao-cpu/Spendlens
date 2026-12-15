"""Deterministic money handling: Decimal parsing and integer cents. The LLM never does arithmetic."""
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_MONEY_RE = re.compile(r"-?\(?\d[\d,]*(?:\.\d+)?\)?|-?\.\d+")


def parse_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Parse '1,234.50', '$12.34', '(3.00)', 'EUR 6,50' -> Decimal. Returns None if unparseable."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("-") or text.startswith("(") or "-" in text[:3]
    match = _MONEY_RE.search(text.replace(" ", ""))
    if not match:
        return None
    num = match.group(0).strip("()-")
    # European decimal comma: '6,50' (single comma, two trailing digits, no dot)
    if "," in num and "." not in num and re.fullmatch(r"\d+,\d{2}", num):
        num = num.replace(",", ".")
    num = num.replace(",", "")
    try:
        d = Decimal(num)
    except InvalidOperation:
        return None
    return -d if negative else d


def to_cents(value: str | int | float | Decimal | None) -> int | None:
    d = parse_decimal(value)
    if d is None:
        return None
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_str(cents: int | None) -> str | None:
    if cents is None:
        return None
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def cents_to_decimal(cents: int | None) -> Decimal | None:
    if cents is None:
        return None
    return (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))


def format_money(cents: int | None, currency: str = "USD") -> str:
    if cents is None:
        return "n/a"
    symbol = {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, "")
    sign = "-" if cents < 0 else ""
    whole = f"{abs(cents) // 100:,}"
    s = f"{sign}{symbol}{whole}.{abs(cents) % 100:02d}"
    return s if symbol else f"{s} {currency}"


def parse_quantity(value: str | None) -> Decimal | None:
    d = parse_decimal(value)
    return abs(d) if d is not None else None
