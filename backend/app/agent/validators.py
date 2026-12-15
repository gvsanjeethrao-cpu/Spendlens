"""Backend-enforced hallucination checks for chatbot answers.

* Numeric validation: every amount/count in the answer must appear in this turn's tool results.
* Source validation: cited receipt ids must come from tool outputs and still exist in SQLite.
* Deterministic fallback: an answer built only from tool results.
"""
import re
from decimal import Decimal, InvalidOperation

from app.db.repository import existing_receipt_ids

_MONTHS = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_STRIP_PATTERNS = [
    r"\b\d{4}-\d{2}-\d{2}\b",                       # ISO dates
    r"\b\d{4}-\d{2}\b",                             # YYYY-MM
    r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",                 # US dates
    rf"\b{_MONTHS}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?\b",  # 'October 17'
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTHS}\b",
    r"\b\d{1,2}:\d{2}\b",                           # times
    r"(?m)^\s*\d+[.)]\s",                           # markdown list markers
    r"#\d+",                                        # receipt references like #12 (checked by source validation)
    r"\breceipt[- ]\d+\b",
    r"\b(?:19|20)\d{2}\b",                          # years
]
_NUMBER_RE = re.compile(r"(?<![\w.])-?[$€£]?\s?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?|(?<![\w.])-?[$€£]?\s?\d+(?:\.\d+)?%?")


def extract_numbers(text: str) -> list[str]:
    t = text
    for pat in _STRIP_PATTERNS:
        t = re.sub(pat, " ", t, flags=re.I)
    return [m.group(0).strip() for m in _NUMBER_RE.finditer(t)]


def _to_decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(re.sub(r"[^\d.-]", "", raw))
    except InvalidOperation:
        return None


def collect_values(obj, out: set[Decimal] | None = None) -> set[Decimal]:
    """Every numeric value found anywhere in tool results/arguments (numbers and numeric strings)."""
    out = set() if out is None else out
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float, Decimal)):
        try:
            out.add(Decimal(str(obj)))
        except InvalidOperation:
            pass
    elif isinstance(obj, str):
        for m in re.finditer(r"-?\d+(?:\.\d+)?", obj.replace(",", "")):
            out.add(Decimal(m.group(0)))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_values(v, out)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            collect_values(v, out)
    return out


def _supported(raw: str, value: Decimal, allowed: set[Decimal]) -> bool:
    v = abs(value)
    decimals = len(raw.split(".")[1].rstrip("%")) if "." in raw else 0
    for a in allowed:
        a = abs(a)
        if abs(a - v) <= Decimal("0.005"):
            return True
        if decimals == 0 and a.quantize(Decimal("1")) == v:  # '$120' for 119.78 is a rounding, accepted
            return True
        if decimals == 1 and a.quantize(Decimal("0.1")) == v:
            return True
    return False


def unsupported_numbers(answer: str, tool_trace: list[dict], question: str = "") -> list[str]:
    allowed = collect_values([t.get("result") for t in tool_trace] + [t.get("arguments") for t in tool_trace])
    allowed |= collect_values(question)
    allowed |= {Decimal(0), Decimal(1)}
    bad = []
    for raw in extract_numbers(answer):
        val = _to_decimal(raw)
        if val is not None and not _supported(raw, val, allowed):
            bad.append(raw)
    return bad


def tool_receipt_ids(tool_trace: list[dict]) -> set[int]:
    ids: set[int] = set()
    for t in tool_trace:
        res = t.get("result") or {}
        ids |= {int(i) for i in res.get("receipt_ids", []) if isinstance(i, int) or str(i).isdigit()}
    return ids


def validate_sources(cited: list[int], tool_trace: list[dict]) -> tuple[list[int], list[int]]:
    """Return (valid, dropped). Valid ids appear in tool outputs AND still exist (checked now)."""
    from_tools = tool_receipt_ids(tool_trace)
    candidates = [i for i in dict.fromkeys(cited) if i in from_tools]
    existing = existing_receipt_ids(candidates)
    valid = [i for i in candidates if i in existing]
    dropped = [i for i in dict.fromkeys(cited) if i not in valid]
    return valid, dropped


def all_tools_empty(tool_trace: list[dict]) -> bool:
    ok = [t for t in tool_trace if t.get("status") == "ok"]
    return bool(ok) and all((t["result"] or {}).get("no_matching_records") for t in ok)


TOOL_TITLES = {
    "get_total_expenses": "Total spending", "get_monthly_expenses": "Monthly spending", "get_expenses_by_category": "Spending by category",
    "get_expenses_by_vendor": "Spending by vendor", "get_receipt_details": "Receipt details", "search_receipts": "Matching receipts",
    "search_products": "Matching products", "similarity_search": "Related receipt text", "get_tip_summary": "Tips",
    "compare_spending_periods": "Period comparison", "get_largest_expenses": "Largest expenses",
}
_ROW_KEYS = ["totals_by_currency", "tips_by_currency", "rows", "exact_matches", "line_items", "results"]
_HIDE = {"receipt_ids", "no_matching_records", "context", "note", "receipt_text", "filters", "text"}


def _table(rows: list[dict], max_rows: int = 12) -> str:
    rows = rows[:max_rows]
    cols = [c for c in rows[0].keys() if c not in _HIDE]
    head = "| " + " | ".join(c.replace("_", " ") for c in cols) + " |\n|" + "---|" * len(cols)
    body = "\n".join("| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |" for r in rows)
    return f"{head}\n{body}"


def fallback_answer(tool_trace: list[dict]) -> str:
    """Deterministic template built directly from tool results (no model-written numbers)."""
    parts = ["I could not verify every figure in my draft, so here are the exact results from your saved records:"]
    for t in tool_trace:
        if t.get("status") != "ok":
            continue
        res = t["result"] or {}
        title = TOOL_TITLES.get(t["name"], t["name"])
        if res.get("no_matching_records"):
            parts.append(f"**{title}:** no matching records.")
            continue
        rows = next((res[k] for k in _ROW_KEYS if isinstance(res.get(k), list) and res[k]), None)
        if rows and isinstance(rows[0], dict):
            parts.append(f"**{title}**\n\n{_table(rows)}")
        else:
            kv = [f"- {k.replace('_', ' ')}: {v}" for k, v in res.items() if k not in _HIDE and not isinstance(v, (list, dict))]
            parts.append(f"**{title}**\n" + "\n".join(kv))
    return "\n\n".join(parts)


def abstention_answer(tool_trace: list[dict]) -> str:
    searched = ", ".join(sorted({TOOL_TITLES.get(t["name"], t["name"]).lower() for t in tool_trace}))
    return ("Your saved, confirmed records don't contain enough information to answer that. "
            f"I checked: {searched}, and found no matching records. "
            "(This means no receipts matched, which is different from matching receipts that total $0.00.)")
