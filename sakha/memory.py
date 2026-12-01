"""Local SQLite memory: chat history, long term notes, action log."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .config import app_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool TEXT NOT NULL,
    args TEXT NOT NULL,
    result TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class Memory:
    """Thread safe wrapper around one sqlite file."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else app_dir() / "memory.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    # ---------- messages ----------
    def add_message(self, role: str, content: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages(role, content, created_at) VALUES (?,?,?)",
                (role, content, time.time()),
            )
            self._conn.commit()

    def recent_messages(self, limit: int = 30) -> list[dict[str, str]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"role": r, "content": c} for r, c in reversed(rows)]

    def clear_messages(self) -> int:
        with self._lock:
            n = self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            self._conn.execute("DELETE FROM messages")
            self._conn.commit()
        return int(n)

    # ---------- notes ----------
    def set_note(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO notes(key, value, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, value, time.time()),
            )
            self._conn.commit()

    def get_note(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM notes WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def list_notes(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM notes ORDER BY updated_at DESC").fetchall()
        return {k: v for k, v in rows}

    def delete_note(self, key: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM notes WHERE key=?", (key,))
            self._conn.commit()
        return cur.rowcount > 0

    # ---------- action log ----------
    def log_action(self, tool: str, args: Any, result: Any) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO actions(tool, args, result, created_at) VALUES (?,?,?,?)",
                (
                    tool,
                    json.dumps(args, ensure_ascii=False, default=str)[:4000],
                    str(result)[:4000],
                    time.time(),
                ),
            )
            self._conn.commit()

    def recent_actions(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT tool, args, result, created_at FROM actions ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {"tool": t, "args": a, "result": r, "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))}
            for t, a, r, ts in rows
        ]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
