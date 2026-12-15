"""Explicit embeddings with the OpenAI Embeddings API (FE524 Week 9 pattern) + token counting."""
import tiktoken

from app.config import get_client, settings

BATCH = 128


def embed_texts(chunks: list[str]) -> list[list[float]]:
    embeds: list[list[float]] = []
    for i in range(0, len(chunks), BATCH):
        resp = get_client().embeddings.create(
            model=settings.openai_embedding_model,   # text-embedding-3-small
            input=chunks[i:i + BATCH],
            encoding_format="float",
        )
        embeds += [d.embedding for d in resp.data]
    return embeds


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]


def _encoding():
    try:
        return tiktoken.encoding_for_model(settings.openai_model)
    except KeyError:
        return tiktoken.get_encoding("o200k_base")


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text))


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    enc = _encoding()
    toks = enc.encode(text)
    if len(toks) <= max_tokens:
        return text
    return enc.decode(toks[:max_tokens]) + " …[truncated]"
