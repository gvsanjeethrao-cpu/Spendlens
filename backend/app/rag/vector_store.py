"""ChromaDB persistent store (cosine distance) for CONFIRMED receipts only.

Embeddings are computed explicitly with `client.embeddings.create()` (app.rag.embeddings) and
passed in with `embeddings=`; Chroma's own embedding functions are not used.
"""
from dataclasses import dataclass
from functools import lru_cache

import chromadb

from app.context import get_context
from app.rag import embeddings as emb
from app.rag.chunking import build_chunks


@lru_cache(maxsize=4)
def _client(path: str) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=path)


def get_collection():
    ctx = get_context()
    ctx.chroma_path.mkdir(parents=True, exist_ok=True)
    return _client(str(ctx.chroma_path)).get_or_create_collection(
        name=ctx.collection_name,
        configuration={"hnsw": {"space": "cosine"}},
        embedding_function=None,
    )


def reset_collection() -> None:
    ctx = get_context()
    client = _client(str(ctx.chroma_path))
    try:
        client.delete_collection(ctx.collection_name)
    except Exception:  # collection did not exist
        pass


@dataclass
class Hit:
    chunk_id: str
    receipt_id: int
    document: str
    metadata: dict
    similarity: float  # cosine similarity = 1 - cosine distance


def upsert_receipt(receipt: dict) -> int:
    """Embed and upsert all chunks for one confirmed receipt. Returns the number of chunks."""
    chunks = build_chunks(receipt)
    if not chunks:
        return 0
    vectors = emb.embed_texts([c["document"] for c in chunks])
    get_collection().upsert(
        ids=[c["id"] for c in chunks],
        embeddings=vectors,
        documents=[c["document"] for c in chunks],
        metadatas=[c["metadata"] for c in chunks],
    )
    return len(chunks)


def delete_receipt(receipt_id: int) -> None:
    get_collection().delete(where={"receipt_id": int(receipt_id)})


def build_where(category: str | None = None, vendor: str | None = None, currency: str | None = None,
                start_date: str | None = None, end_date: str | None = None, has_handwritten_note: bool | None = None,
                chunk_type: str | None = None) -> dict | None:
    clauses = []
    if category:
        clauses.append({"category": category})
    if vendor:
        clauses.append({"vendor": vendor})
    if currency:
        clauses.append({"currency": currency})
    if start_date:
        clauses.append({"date": {"$gte": int(start_date.replace("-", ""))}})
    if end_date:
        clauses.append({"date": {"$lte": int(end_date.replace("-", ""))}})
    if has_handwritten_note is not None:
        clauses.append({"has_handwritten_note": has_handwritten_note})
    if chunk_type:
        clauses.append({"chunk_type": chunk_type})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def query(text: str, k: int = 5, where: dict | None = None, query_embedding: list[float] | None = None) -> list[Hit]:
    """Course retrieval steps: embed query -> cosine similarity -> sort descending -> top-K."""
    col = get_collection()
    if col.count() == 0:
        return []
    qv = query_embedding or emb.embed_query(text)
    res = col.query(query_embeddings=[qv], n_results=min(k, col.count()), where=where,
                    include=["documents", "metadatas", "distances"])
    hits = []
    for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append(Hit(chunk_id=cid, receipt_id=int(meta["receipt_id"]), document=doc, metadata=meta, similarity=1.0 - float(dist)))
    hits.sort(key=lambda h: h.similarity, reverse=True)
    return hits


def count() -> int:
    return get_collection().count()


def retrieved_knowledge_context(hits: list[Hit], max_tokens: int) -> str:
    """Course XML format for augmented context, capped with tiktoken."""
    context = []
    for i, hit in enumerate(hits):
        context.append(f"""
<retrieved_knowledge id="receipt-{hit.receipt_id}-chunk-{i}">
{hit.document}
</retrieved_knowledge>
""".strip())
    return emb.truncate_to_tokens("\n".join(context), max_tokens)
