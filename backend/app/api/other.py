"""Analytics, chat, settings/admin, health and evaluation-results endpoints."""
import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app import demo
from app import receipts_service as svc
from app.agent.chat import chat
from app.analytics import metrics
from app.config import PROJECT_ROOT, openai_configured, settings
from app.db import repository as repo
from app.ocr import tesseract, trocr
from app.rag import vector_store
from app.structure.schema import CategoryIn, ChatRequest, SettingsUpdate

router = APIRouter(prefix="/api")
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"


# ----------------------------------------------------------------------------- analytics


@router.get("/analytics/dashboard", tags=["analytics"])
def dashboard(start_date: str | None = None, end_date: str | None = None, category: str | None = None,
              vendor: str | None = None, currency: str | None = None):
    return metrics.dashboard(metrics.Filters(start_date, end_date, category, vendor, currency))


@router.get("/analytics/filters", tags=["analytics"])
def filter_options():
    return {**metrics.filter_options(), "categories": repo.list_categories()}


# ----------------------------------------------------------------------------- chat


@router.post("/chat", tags=["chat"])
def post_chat(body: ChatRequest):
    if not body.message.strip():
        raise HTTPException(400, "Message is empty.")
    if not openai_configured():
        raise HTTPException(503, "OPENAI_API_KEY is not configured on the server.")
    return chat(body.message.strip(), body.conversation_id)


@router.get("/conversations", tags=["chat"])
def conversations():
    return repo.list_conversations()


@router.get("/conversations/{conversation_id}/messages", tags=["chat"])
def messages(conversation_id: int):
    return repo.get_messages(conversation_id)


@router.delete("/conversations/{conversation_id}", tags=["chat"])
def delete_conversation(conversation_id: int):
    repo.delete_conversation(conversation_id)
    return {"deleted": conversation_id}


# ----------------------------------------------------------------------------- settings / admin


@router.get("/settings", tags=["settings"])
def get_settings():
    return {"default_currency": repo.get_setting("default_currency", settings.default_currency),
            "categories": repo.list_categories(), "has_demo_data": demo.has_demo_data()}


@router.put("/settings", tags=["settings"])
def put_settings(body: SettingsUpdate):
    if body.default_currency:
        if len(body.default_currency) != 3:
            raise HTTPException(400, "Currency must be a 3-letter ISO 4217 code.")
        repo.set_setting("default_currency", body.default_currency.upper())
    return get_settings()


@router.post("/categories", tags=["settings"])
def add_category(body: CategoryIn):
    if not body.name.strip():
        raise HTTPException(400, "Category name is required.")
    try:
        repo.add_category(body.name, body.color or "#64748b")
    except Exception:
        raise HTTPException(400, "A category with that name already exists.")
    return repo.list_categories()


def _reindex_category(name: str) -> None:
    from app.db.database import get_conn
    with get_conn() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM receipts WHERE status='confirmed' AND category = ?", (name,))]
    for rid in ids:
        vector_store.delete_receipt(rid)
        vector_store.upsert_receipt(repo.get_receipt(rid))


@router.put("/categories/{cat_id}", tags=["settings"])
def rename_category(cat_id: int, body: CategoryIn):
    try:
        old = repo.rename_category(cat_id, body.name, body.color)
    except KeyError:
        raise HTTPException(404, "Category not found.")
    except Exception:
        raise HTTPException(400, "A category with that name already exists.")
    if old != body.name.strip():
        _reindex_category(body.name.strip())   # keep Chroma metadata in sync with the rename
    return repo.list_categories()


@router.delete("/categories/{cat_id}", tags=["settings"])
def delete_category(cat_id: int):
    if len(repo.list_categories()) <= 1:
        raise HTTPException(400, "At least one category is required.")
    try:
        repo.delete_category(cat_id)
    except KeyError:
        raise HTTPException(404, "Category not found.")
    _reindex_category("Miscellaneous")
    return repo.list_categories()


@router.post("/admin/rebuild-index", tags=["settings"])
def rebuild_index():
    return svc.rebuild_index()


@router.post("/demo/load", tags=["settings"])
def load_demo():
    if demo.has_demo_data():
        raise HTTPException(400, "Demo data is already loaded.")
    return demo.load_demo_data()


@router.delete("/demo", tags=["settings"])
def clear_demo():
    return demo.clear_demo_data()


@router.get("/health", tags=["settings"])
def health():
    try:
        chunks = vector_store.count()
    except Exception:
        chunks = None
    return {"status": "ok", "openai_configured": openai_configured(), "model": settings.openai_model,
            "reasoning_effort": settings.openai_reasoning_effort, "embedding_model": settings.openai_embedding_model,
            "tesseract_available": tesseract.available(), "tesseract_path": tesseract.tesseract_path(),
            "trocr_enabled": settings.trocr_enabled, "trocr_loaded": trocr.is_loaded(), "vector_chunks": chunks,
            "server_date": date.today().isoformat()}


# ----------------------------------------------------------------------------- evaluation results (read-only)


@router.get("/evaluation/latest", tags=["evaluation"])
def evaluation_latest():
    path = RESULTS_DIR / "latest.json"
    if not path.exists():
        return {"available": False, "command": "uv run python -m evaluation.run_eval"}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    runs = sorted(p.name for p in RESULTS_DIR.glob("eval_*.json"))
    return {"available": True, "runs": runs, **data}


@router.get("/evaluation/runs/{name}", tags=["evaluation"])
def evaluation_run(name: str):
    path = RESULTS_DIR / Path(name).name
    if not path.exists() or path.suffix != ".json":
        raise HTTPException(404, "Run not found.")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
