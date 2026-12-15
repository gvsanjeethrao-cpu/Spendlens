"""Which SQLite file and Chroma collection the app is currently working against.

The production app uses the paths from Settings. The evaluation module switches to its own
SQLite file and Chroma collection so evaluation never touches real expense records.
"""
from dataclasses import dataclass
from pathlib import Path

from app.config import settings


@dataclass
class DataContext:
    sqlite_path: Path
    chroma_path: Path
    collection_name: str


_active = DataContext(settings.sqlite_path, settings.chroma_path, settings.chroma_collection)


def get_context() -> DataContext:
    return _active


def set_context(ctx: DataContext) -> None:
    global _active
    _active = ctx
