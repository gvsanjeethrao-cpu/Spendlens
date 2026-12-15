"""Test fixtures: an isolated SQLite file + Chroma collection per test, and a deterministic
offline embedding function (bag-of-words hashing) so tests never call the OpenAI API."""
import hashlib
import json
import math
import re
import uuid
from types import SimpleNamespace

import pytest

from app import context
from app.db.database import get_conn, init_db
from app.db import repository as repo
from app.rag import embeddings
from app.validation.checks import final_amount_cents

DIM = 256


def fake_embed(texts: list[str]) -> list[list[float]]:
    out = []
    for t in texts:
        v = [0.0] * DIM
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    ctx = context.DataContext(tmp_path / "test.db", tmp_path / "chroma", f"test_{uuid.uuid4().hex[:8]}")
    old = context.get_context()
    context.set_context(ctx)
    monkeypatch.setattr(embeddings, "embed_texts", fake_embed)
    init_db()
    yield ctx
    context.set_context(old)


def make_receipt(vendor="Trader Joe's", date="2026-11-10", items=(("Bananas", "1", 99),), tax=0, tip=None, currency="USD",
                 category="Groceries", status="confirmed", notes=(), file_hash=None, receipt_number=None) -> int:
    line_items = [{"description": d, "quantity": q, "unit_price_cents": c, "line_total_cents": c * int(q)} for d, q, c in items]
    subtotal = sum(li["line_total_cents"] for li in line_items)
    rec = {"vendor_name": vendor, "transaction_date": date, "transaction_time": "12:00", "receipt_number": receipt_number,
           "currency": currency, "subtotal_cents": subtotal, "tax_cents": tax, "discount_cents": None, "tip_cents": tip,
           "printed_total_cents": subtotal + tax, "handwritten_total_cents": (subtotal + tax + tip) if tip else None,
           "payment_method": "VISA", "category": category, "category_confidence": 1.0, "line_items": line_items,
           "charges": [], "notes": list(notes)}
    with get_conn() as conn:
        rid = repo.insert_receipt(conn, file_hash=file_hash, file_path=None, file_name=None, mime_type=None, status=status)
        repo.write_record(conn, rid, rec, final_amount_cents(rec))
        repo.set_processing_fields(conn, rid, validation_json="[]", duplicate_json="[]")
    return rid


# ------------------------------------------------------------------ mocked OpenAI client


def fn_call(name: str, args: dict, call_id: str = "call_1"):
    return SimpleNamespace(type="function_call", name=name, arguments=json.dumps(args), call_id=call_id)


def msg(text: str):
    return SimpleNamespace(type="message", role="assistant", content=[SimpleNamespace(type="output_text", text=text)])


class MockClient:
    """Scripted Responses API. Each step is either a list of output items (e.g. function calls) or a
    parsed object (e.g. a ChatAnswer), returned as the next `responses.parse` result."""

    def __init__(self, steps: list):
        self.calls: list[dict] = []
        self._steps = list(steps)
        self.responses = SimpleNamespace(create=self._call, parse=self._call)

    def _call(self, **kw):
        self.calls.append(kw)
        step = self._steps.pop(0)
        if isinstance(step, list):
            return SimpleNamespace(output=step, output_parsed=None)
        return SimpleNamespace(output=[msg(getattr(step, "answer_markdown", str(step)))], output_parsed=step)
