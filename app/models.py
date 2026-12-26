"""Structure de la base SQLite."""
import secrets
import sqlite3
from contextlib import contextmanager

from . import config

TABLES = """
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT,
    filename TEXT NOT NULL,
    profile TEXT NOT NULL,
    report TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL REFERENCES analyses(id),
    role TEXT NOT NULL,
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    analysis_id INTEGER PRIMARY KEY REFERENCES analyses(id),
    raw BLOB NOT NULL
);
"""


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(TABLES)
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(analyses)")}
        if "public_id" not in columns:
            conn.execute("ALTER TABLE analyses ADD COLUMN public_id TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_analyses_public_id ON analyses(public_id)"
        )
        rows = conn.execute("SELECT id FROM analyses WHERE public_id IS NULL").fetchall()
        for row in rows:
            conn.execute(
                "UPDATE analyses SET public_id = ? WHERE id = ?",
                (secrets.token_urlsafe(9), row["id"]),
            )
