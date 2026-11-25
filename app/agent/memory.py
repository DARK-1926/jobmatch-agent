"""Per-user preferences and conversation history with a rolling summary."""
import json
from typing import Any

from app.db import Conn

PREF_KEYS = ("roles", "skills", "locations", "remote", "seniority", "salary_min", "blocklist")
LIST_KEYS = ("roles", "skills", "locations", "blocklist")


def ensure_user(conn: Conn, user_id: str) -> None:
    conn.execute("INSERT INTO users (id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))


def save_preference(conn: Conn, user_id: str, key: str, value: Any) -> dict[str, Any]:
    if key not in PREF_KEYS:
        raise ValueError(f"unknown preference '{key}', use one of {PREF_KEYS}")
    if key in LIST_KEYS:
        # Merge lists so "also Go" adds to earlier skills instead of replacing them.
        new = value if isinstance(value, list) else [value]
        old = get_preferences(conn, user_id).get(key, [])
        value = sorted({*map(str, old), *map(str, new)}, key=str.lower)
    conn.execute(
        """INSERT INTO preferences (user_id, key, value) VALUES (%s, %s, %s)
           ON CONFLICT (user_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()""",
        (user_id, key, json.dumps(value)))
    return {key: value}


def get_preferences(conn: Conn, user_id: str) -> dict[str, Any]:
    rows = conn.execute("SELECT key, value FROM preferences WHERE user_id = %s", (user_id,)).fetchall()
    return {r["key"]: r["value"] for r in rows}


def get_or_create_conversation(conn: Conn, user_id: str) -> int:
    row = conn.execute("SELECT id FROM conversations WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
                       (user_id,)).fetchone()
    if row:
        return int(row["id"])
    return int(conn.execute("INSERT INTO conversations (user_id) VALUES (%s) RETURNING id",
                            (user_id,)).fetchone()["id"])  # type: ignore[index]


def add_message(conn: Conn, conv_id: int, role: str, content: str) -> None:
    conn.execute("INSERT INTO messages (conversation_id, role, content) VALUES (%s, %s, %s)",
                 (conv_id, role, content))


def load_history(conn: Conn, conv_id: int) -> tuple[str, list[dict[str, str]]]:
    summary = conn.execute("SELECT summary FROM conversations WHERE id = %s", (conv_id,)).fetchone()["summary"]  # type: ignore[index]
    rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id = %s AND NOT summarized ORDER BY id",
                        (conv_id,)).fetchall()
    return summary, [{"role": r["role"], "content": r["content"]} for r in rows]


def roll_summary(conn: Conn, conv_id: int, keep: int, summarize: Any) -> bool:
    """If more than `keep` unsummarised messages exist, fold the oldest into the summary.

    `summarize(old_summary, messages) -> str` is injected so tests can avoid the LLM.
    """
    rows = conn.execute("SELECT id, role, content FROM messages WHERE conversation_id = %s AND NOT summarized ORDER BY id",
                        (conv_id,)).fetchall()
    if len(rows) <= keep:
        return False
    old = rows[: len(rows) - keep]
    summary = conn.execute("SELECT summary FROM conversations WHERE id = %s", (conv_id,)).fetchone()["summary"]  # type: ignore[index]
    new_summary = summarize(summary, [{"role": r["role"], "content": r["content"]} for r in old])
    conn.execute("UPDATE conversations SET summary = %s WHERE id = %s", (new_summary[:4000], conv_id))
    conn.execute("UPDATE messages SET summarized = TRUE WHERE id = ANY(%s)", ([r["id"] for r in old],))
    return True


def simple_summary(old: str, msgs: list[dict[str, str]]) -> str:
    """Cheap, deterministic summary: keeps the user's own words (truncated). No LLM call."""
    said = " | ".join(m["content"][:200] for m in msgs if m["role"] == "user")
    return (old + " | " + said).strip(" |") if said else old
