"""Token-budget paths: categorization skips its LLM call only when extraction and kNN agree."""
from conftest import make_receipt

from app.categorization import categorizer
from app.db import repository as repo
from app.rag import vector_store
from app.structure.schema import CategoryPrediction

CATS = ["Groceries", "Food & Dining", "Miscellaneous"]


def _index(**kw):
    rid = make_receipt(**kw)
    vector_store.upsert_receipt(repo.get_receipt(rid))
    return rid


def _spy(monkeypatch):
    calls = []

    def fake(text, categories, k=5, query_embedding=None):
        calls.append(text)
        return CategoryPrediction(category="Food & Dining", confidence=0.7, rationale="llm"), []
    monkeypatch.setattr(categorizer, "retrieval_few_shot", fake)
    return calls


def test_confident_extraction_agreeing_with_knn_skips_llm_call(monkeypatch):
    calls = _spy(monkeypatch)
    for _ in range(3):
        _index(vendor="Trader Joe's", items=(("Bananas", "1", 99), ("Milk", "1", 399)), category="Groceries")
    text = categorizer.describe("Trader Joe's", "4.98", ["Bananas", "Milk"], "USD")
    pred, ids, llm = categorizer.categorize_receipt(text, CATS, "Groceries", 0.95)
    assert pred.category == "Groceries" and llm is False and not calls and ids


def test_low_confidence_or_disagreement_calls_llm(monkeypatch):
    calls = _spy(monkeypatch)
    _index(vendor="Trader Joe's", items=(("Bananas", "1", 99),), category="Groceries")
    text = categorizer.describe("Trader Joe's", "0.99", ["Bananas"], "USD")
    assert categorizer.categorize_receipt(text, CATS, "Groceries", 0.5)[2] is True          # not confident
    assert categorizer.categorize_receipt(text, CATS, "Food & Dining", 0.99)[2] is True     # kNN disagrees
    assert categorizer.categorize_receipt(text, CATS, "Not A Category", 0.99)[2] is True   # unknown category
    assert len(calls) == 3


def test_no_confirmed_receipts_calls_llm(monkeypatch):
    calls = _spy(monkeypatch)
    pred, _, llm = categorizer.categorize_receipt("$5.00, Cafe, items: latte", CATS, "Food & Dining", 0.99)
    assert llm is True and len(calls) == 1
