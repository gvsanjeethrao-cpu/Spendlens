"""Measure real token usage of the main workloads (uses a throwaway DB under data_tokens/).

Run:  uv run python scripts/measure_tokens.py
Records usage from every Responses API call (input, cached input, output, reasoning) by label.
"""
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from app import context  # noqa: E402
from app.config import get_client  # noqa: E402
from app.db.database import init_db  # noqa: E402

usage = defaultdict(lambda: defaultdict(int))
current = {"label": "other"}


def wrap(fn):
    def inner(**kw):
        r = fn(**kw)
        u = getattr(r, "usage", None)
        if u:
            d = usage[current["label"]]
            d["calls"] += 1
            d["input"] += u.input_tokens
            d["cached"] += getattr(u.input_tokens_details, "cached_tokens", 0) or 0
            d["output"] += u.output_tokens
            d["reasoning"] += getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0
        return r
    return inner


def main(tag: str):
    tmp = ROOT / "data_tokens"
    shutil.rmtree(tmp, ignore_errors=True)
    context.set_context(context.DataContext(tmp / "t.db", tmp / "chroma", "tok"))
    init_db()
    c = get_client()
    c.responses.create = wrap(c.responses.create)
    c.responses.parse = wrap(c.responses.parse)

    from app import demo
    from app.agent.chat import chat
    from app.db.repository import category_names
    from app.extraction.pipeline import run_pipeline
    demo.load_demo_data()
    for f in ["r02_restaurant_tip.jpg", "r05_handwritten_note.jpg", "r10_invoice_pdf.pdf"]:
        current["label"] = "receipt_processing"
        data = (ROOT / "samples" / f).read_bytes()
        run_pipeline(data, "application/pdf" if f.endswith(".pdf") else "image/jpeg", category_names())
    current["label"] = "chat"
    conv = None
    for q in ["How much did I spend last month?", "Compare my spending in October and November.",
              "What products did I purchase at Costco?", "And what about Trader Joe's?"]:
        conv = chat(q, conv)["conversation_id"]
    out = {k: dict(v) for k, v in usage.items()}
    for k, v in out.items():
        v["uncached_input"] = v["input"] - v["cached"]
    print(json.dumps(out, indent=1))
    (ROOT / "evaluation" / "results" / f"tokens_{tag}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "run")
