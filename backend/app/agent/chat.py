"""Conversation handling: stateless input_list rebuilt from SQLite history each turn (Week 12),
trimmed to the most recent N turns plus a short summary of earlier questions."""
from app.agent.loop import run_agent
from app.analytics.metrics import available_currencies
from app.config import settings
from app.db import repository as repo


def build_history(messages: list[dict], max_turns: int | None = None) -> list[dict]:
    max_turns = max_turns or settings.history_max_turns
    turns = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] in ("user", "assistant")]
    keep = turns[-2 * max_turns:]
    older = turns[: len(turns) - len(keep)]
    history = []
    if older:
        asked = "; ".join(m["content"][:120] for m in older if m["role"] == "user")
        history.append({"role": "developer", "content": f"Summary of earlier turns: the user previously asked: {asked}"})
    return history + keep


def source_details(ids: list[int]) -> list[dict]:
    out = []
    for rid in ids:
        r = repo.get_receipt(rid)
        if r:
            out.append({"receipt_id": rid, "vendor": r["vendor_name"], "date": r["transaction_date"],
                        "amount": r["amount"], "currency": r["currency"], "category": r["category"]})
    return out


def chat(message: str, conversation_id: int | None = None) -> dict:
    if conversation_id is None:
        conversation_id = repo.create_conversation(message.strip()[:60] or "New conversation")
    history = build_history(repo.get_messages(conversation_id))
    result = run_agent(message, history, categories=repo.category_names(), currencies=available_currencies())
    result["sources"] = source_details(result["cited_receipt_ids"])
    repo.add_message(conversation_id, "user", message)
    payload = {k: result[k] for k in ("sources", "tool_trace", "chart", "insufficient_data", "validation", "latency_ms", "model")}
    message_id = repo.add_message(conversation_id, "assistant", result["answer_markdown"], payload)
    return {"conversation_id": conversation_id, "message_id": message_id, **result}
