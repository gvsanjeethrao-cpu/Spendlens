"""SQLite schema and connection helper (Python sqlite3, parameterized queries only)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.context import get_context

# Colors follow the validated categorical palette order (slots 1-8); slots 9-12 are muted tones
# that always appear with a text label. Charts show the top 7 categories and fold the rest into "Other".
DEFAULT_CATEGORIES = [
    ("Transportation", "#257de0"),
    ("Food & Dining", "#f47230"),
    ("Groceries", "#00b894"),
    ("Shopping", "#f2a600"),
    ("Entertainment", "#ee7fac"),
    ("Utilities", "#008a17"),
    ("Clothing", "#6a4ce2"),
    ("Healthcare", "#ec4647"),
    ("Travel", "#0e7490"),
    ("Personal Care", "#a16207"),
    ("Education", "#475569"),
    ("Miscellaneous", "#94a3b8"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#64748b'
);
CREATE TABLE IF NOT EXISTS vendors (
    id INTEGER PRIMARY KEY,
    normalized_name TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed')),
    is_demo INTEGER NOT NULL DEFAULT 0,
    vendor_id INTEGER REFERENCES vendors(id),
    vendor_name TEXT,
    transaction_date TEXT,
    date_int INTEGER,
    transaction_time TEXT,
    receipt_number TEXT,
    currency TEXT,
    subtotal_cents INTEGER,
    tax_cents INTEGER,
    discount_cents INTEGER,
    charges_cents INTEGER,
    tip_cents INTEGER,
    printed_total_cents INTEGER,
    handwritten_total_cents INTEGER,
    amount_cents INTEGER,
    payment_method TEXT,
    category TEXT,
    category_confidence REAL,
    file_hash TEXT,
    file_path TEXT,
    file_name TEXT,
    mime_type TEXT,
    raw_ocr_text TEXT,
    trocr_text TEXT,
    extraction_json TEXT,
    validation_json TEXT,
    duplicate_json TEXT,
    processing_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    confirmed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_receipts_status_date ON receipts(status, transaction_date);
CREATE INDEX IF NOT EXISTS idx_receipts_hash ON receipts(file_hash);
CREATE TABLE IF NOT EXISTS line_items (
    id INTEGER PRIMARY KEY,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    description TEXT,
    quantity TEXT,
    unit_price_cents INTEGER,
    line_total_cents INTEGER
);
CREATE INDEX IF NOT EXISTS idx_line_items_receipt ON line_items(receipt_id);
CREATE TABLE IF NOT EXISTS additional_charges (
    id INTEGER PRIMARY KEY,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    label TEXT,
    amount_cents INTEGER
);
CREATE TABLE IF NOT EXISTS handwritten_notes (
    id INTEGER PRIMARY KEY,
    receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    payload_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def get_conn():
    """Open a connection to the active database; commit on success, roll back on error."""
    conn = _connect(get_context().sqlite_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            conn.executemany("INSERT INTO categories(name, color) VALUES (?, ?)", DEFAULT_CATEGORIES)
        conn.execute("INSERT OR IGNORE INTO app_settings(key, value) VALUES ('default_currency', 'USD')")


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]
