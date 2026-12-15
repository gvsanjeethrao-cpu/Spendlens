"""Typed application configuration (FE524 Week 2 pattern: Pydantic Settings + SecretStr).

The API key is read from `.env`, kept as a SecretStr so it is never printed, and passed
explicitly to `OpenAI(api_key=...)` so it is obvious how authentication happens.
"""
from functools import lru_cache
from pathlib import Path

from openai import OpenAI
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-6-luna"
    openai_reasoning_effort: str = "low"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_base_url: str | None = None  # optional: course-provided endpoint

    # Storage
    data_dir: Path = PROJECT_ROOT / "data"
    sqlite_path: Path = PROJECT_ROOT / "data" / "spendlens.db"
    chroma_path: Path = PROJECT_ROOT / "data" / "chroma"
    chroma_collection: str = "receipts"

    # Document processing
    tesseract_cmd: str | None = None
    trocr_enabled: bool = True
    trocr_model: str = "microsoft/trocr-base-handwritten"
    trocr_max_regions: int = 8

    # Agent
    max_tool_steps: int = 6
    compaction_enabled: bool = True
    compact_threshold: int = 200_000
    history_max_turns: int = 6
    max_tool_output_tokens: int = 1_500
    max_context_tokens: int = 2_500
    retrieved_context_tokens: int = 800      # <retrieved_knowledge> budget inside similarity_search results

    # Token budget (extraction / categorization)
    extraction_examples: int = 4             # few-shot receipts sent with every extraction (0-4)
    example_image_detail: str = "low"        # "low" (~85 tokens/image) or "high" for the few-shot example images
    categorize_skip_confidence: float = 0.85 # skip the categorization call if extraction >= this AND kNN agree
    prompt_cache_key: str = "spendlens"      # routes requests with the same static prefix to the same cache

    default_currency: str = "USD"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # `.env` may contain `export KEY=value` lines and unrelated keys (course file).
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    """Create the OpenAI client once, passing the key explicitly (never from implicit env)."""
    api_key = settings.openai_api_key.get_secret_value()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set. Copy .env.example to .env and add your key.")
    return OpenAI(api_key=api_key, base_url=settings.openai_base_url)


def openai_configured() -> bool:
    return bool(settings.openai_api_key.get_secret_value())
