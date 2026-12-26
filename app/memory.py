"""Mémoire : analyses sauvegardées et historique des questions."""
import json
import secrets

from . import config
from .models import connect


def save_analysis(filename: str, profile: dict, report: str) -> str:
    public_id = secrets.token_urlsafe(9)
    with connect() as conn:
        conn.execute(
            "INSERT INTO analyses (public_id, filename, profile, report) VALUES (?, ?, ?, ?)",
            (public_id, filename, json.dumps(profile), report),
        )
    return public_id


def get_analysis(public_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, public_id, filename, profile, report FROM analyses WHERE public_id = ?",
            (public_id,),
        ).fetchone()
    if not row:
        return None
    data = dict(row)
    return {
        "id": data["public_id"],
        "filename": data["filename"],
        "profile": json.loads(data["profile"]),
        "report": data["report"],
        "_row_id": data["id"],
    }


def add_exchange(public_id: str, question: str, answer: str) -> None:
    analysis = get_analysis(public_id)
    if analysis is None:
        return
    with connect() as conn:
        conn.executemany(
            "INSERT INTO messages (analysis_id, role, content) VALUES (?, ?, ?)",
            [(analysis["_row_id"], "human", question), (analysis["_row_id"], "ai", answer)],
        )


def save_dataset(public_id: str, raw: bytes) -> None:
    analysis = get_analysis(public_id)
    if analysis is None:
        return
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO datasets (analysis_id, raw) VALUES (?, ?)",
            (analysis["_row_id"], raw),
        )


def get_dataset(public_id: str) -> bytes | None:
    analysis = get_analysis(public_id)
    if analysis is None:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT raw FROM datasets WHERE analysis_id = ?", (analysis["_row_id"],)
        ).fetchone()
    return bytes(row["raw"]) if row else None


def get_history(public_id: str) -> list[tuple[str, str]]:
    analysis = get_analysis(public_id)
    if analysis is None:
        return []
    with connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE analysis_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (analysis["_row_id"], config.HISTORY_LIMIT),
        ).fetchall()
    return [(r["role"], r["content"]) for r in reversed(rows)]
