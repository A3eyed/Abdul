"""SQLite persistent memory: sessions, messages, facts, reminders."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(id)
                );
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT,
                    value TEXT NOT NULL,
                    source TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    due_at TEXT,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(key, value, content='facts', content_rowid='id');
                CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
                    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
                END;
                CREATE TRIGGER IF NOT EXISTS facts_ad AFTER DELETE ON facts BEGIN
                    INSERT INTO facts_fts(facts_fts, rowid, key, value) VALUES ('delete', old.id, old.key, old.value);
                END;
                CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE ON facts BEGIN
                    INSERT INTO facts_fts(facts_fts, rowid, key, value) VALUES ('delete', old.id, old.key, old.value);
                    INSERT INTO facts_fts(rowid, key, value) VALUES (new.id, new.key, new.value);
                END;
                """
            )

    def ensure_session(self, session_id: str, title: str | None = None) -> None:
        now = _now()
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row:
                conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
            else:
                conn.execute(
                    "INSERT INTO sessions(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (session_id, title or session_id, now, now),
                )

    def add_message(self, session_id: str, role: str, content: str) -> None:
        self.ensure_session(session_id)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages(session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (session_id, role, content, _now()),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (_now(), session_id))

    def get_messages(self, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, created_at FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def remember(self, value: str, key: str | None = None, source: str = "user") -> dict[str, Any]:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO facts(key, value, source, created_at) VALUES (?, ?, ?, ?)",
                (key, value, source, _now()),
            )
            fact_id = cur.lastrowid
        return {"id": fact_id, "key": key, "value": value}

    def recall(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        q = (query or "").strip()
        with self._connect() as conn:
            if q:
                try:
                    rows = conn.execute(
                        """
                        SELECT f.id, f.key, f.value, f.source, f.created_at
                        FROM facts_fts
                        JOIN facts f ON f.id = facts_fts.rowid
                        WHERE facts_fts MATCH ?
                        ORDER BY f.id DESC
                        LIMIT ?
                        """,
                        (q, limit),
                    ).fetchall()
                    if rows:
                        return [dict(r) for r in rows]
                except sqlite3.OperationalError:
                    pass
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT id, key, value, source, created_at FROM facts
                    WHERE value LIKE ? OR IFNULL(key, '') LIKE ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (like, like, limit),
                ).fetchall()
                return [dict(r) for r in rows]
            rows = conn.execute(
                "SELECT id, key, value, source, created_at FROM facts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def forget(self, fact_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
            return cur.rowcount > 0

    def add_reminder(self, text: str, due_at: str | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO reminders(text, due_at, created_at) VALUES (?, ?, ?)",
                (text, due_at, _now()),
            )
            return {"id": cur.lastrowid, "text": text, "due_at": due_at}

    def due_reminders(self) -> list[dict[str, Any]]:
        now = _now()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, text, due_at, created_at FROM reminders
                WHERE done = 0 AND (due_at IS NULL OR due_at <= ?)
                ORDER BY id ASC
                """,
                (now,),
            ).fetchall()
        return [dict(r) for r in rows]

    def complete_reminder(self, reminder_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE reminders SET done = 1 WHERE id = ?", (reminder_id,))
            return cur.rowcount > 0

    def memory_block(self, query: str = "", limit: int = 8) -> str:
        facts = self.recall(query, limit=limit) if query else self.recall("", limit=limit)
        if not facts:
            facts = self.recall("", limit=limit)
        lines = []
        for fact in facts:
            prefix = f"{fact['key']}: " if fact.get("key") else ""
            lines.append(f"- {prefix}{fact['value']}")
        reminders = self.due_reminders()
        for item in reminders[:5]:
            lines.append(f"- reminder: {item['text']}")
        return "\n".join(lines)

    def export_json(self) -> str:
        payload = {
            "sessions": self.list_sessions(),
            "facts": self.recall("", limit=1000),
            "reminders": self.due_reminders(),
        }
        return json.dumps(payload, indent=2)
