"""Local SQLite memory: chat history, summaries, notes, tasks, action log.

Three kinds of memory:
  * messages   - the raw conversation (trimmed over time)
  * summaries  - a rolling summary of the older conversation (long term memory)
  * notes      - small facts the agent chose to remember
  * tasks      - a to-do list so a long job can survive a restart
"""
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
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    up_to_id INTEGER NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    steps TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'open',
    note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool TEXT NOT NULL,
    args TEXT NOT NULL,
    result TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    prompt TEXT NOT NULL,
    time TEXT NOT NULL,
    days TEXT NOT NULL DEFAULT 'daily',
    enabled INTEGER NOT NULL DEFAULT 1,
    last_run REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool TEXT NOT NULL,
    summary TEXT NOT NULL,
    ops TEXT NOT NULL,
    undoable INTEGER NOT NULL DEFAULT 1,
    undone INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS watches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder TEXT NOT NULL,
    pattern TEXT NOT NULL DEFAULT '*',
    action TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_scan REAL NOT NULL DEFAULT 0,
    fired INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    watch_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    mtime REAL NOT NULL,
    size INTEGER NOT NULL,
    PRIMARY KEY (watch_id, path)
);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '',
    score INTEGER NOT NULL DEFAULT 1,
    uses INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    steps TEXT NOT NULL,
    runs INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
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
    def add_message(self, role: str, content: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages(role, content, created_at) VALUES (?,?,?)",
                (role, content, time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def recent_messages(self, limit: int = 30) -> list[dict[str, str]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"role": r, "content": c} for r, c in reversed(rows)]

    def count_messages(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])

    def messages_after(self, message_id: int, limit: int = 60) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, role, content FROM messages WHERE id > ? ORDER BY id LIMIT ?",
                (message_id, limit),
            ).fetchall()
        return [{"id": i, "role": r, "content": c} for i, r, c in rows]

    def max_message_id(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT MAX(id) FROM messages").fetchone()
        return int(row[0] or 0)

    def search_messages(self, query: str, limit: int = 15) -> list[dict[str, Any]]:
        """Find old messages by keyword - the agent's long term recall."""
        needle = f"%{query.strip()}%"
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, role, content, created_at FROM messages "
                "WHERE content LIKE ? ORDER BY id DESC LIMIT ?",
                (needle, limit),
            ).fetchall()
        return [
            {
                "id": i,
                "role": r,
                "text": c[:600],
                "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
            }
            for i, r, c, ts in rows
        ]

    def prune_messages(self, keep_last: int = 200) -> int:
        """Drop very old rows once they are covered by a summary."""
        with self._lock:
            keep_from = self._conn.execute(
                "SELECT id FROM messages ORDER BY id DESC LIMIT 1 OFFSET ?", (keep_last,)
            ).fetchone()
            if not keep_from:
                return 0
            cur = self._conn.execute("DELETE FROM messages WHERE id < ?", (keep_from[0],))
            self._conn.commit()
            return int(cur.rowcount or 0)

    def clear_messages(self) -> int:
        with self._lock:
            n = self._conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            self._conn.execute("DELETE FROM messages")
            self._conn.execute("DELETE FROM summaries")
            self._conn.commit()
        return int(n)

    # ---------- summaries ----------
    def add_summary(self, text: str, up_to_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO summaries(text, up_to_id, created_at) VALUES (?,?,?)",
                (text, up_to_id, time.time()),
            )
            self._conn.commit()

    def latest_summary(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT text, up_to_id FROM summaries ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return {"text": row[0], "up_to_id": int(row[1])}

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

    # ---------- tasks ----------
    def add_task(self, title: str, steps: list[str] | None = None) -> int:
        now = time.time()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO tasks(title, steps, status, created_at, updated_at) VALUES (?,?,?,?,?)",
                (title, json.dumps(steps or [], ensure_ascii=False), "open", now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_tasks(self, status: str = "", limit: int = 30) -> list[dict[str, Any]]:
        sql = "SELECT id, title, steps, status, note, updated_at FROM tasks"
        params: list[Any] = []
        if status:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for i, title, steps, st, note, ts in rows:
            try:
                step_list = json.loads(steps)
            except json.JSONDecodeError:
                step_list = []
            out.append({
                "id": i, "title": title, "steps": step_list, "status": st, "note": note,
                "updated": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
            })
        return out

    def update_task(self, task_id: int, status: str = "", note: str = "") -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE tasks SET status = COALESCE(NULLIF(?, ''), status), "
                "note = COALESCE(NULLIF(?, ''), note), updated_at = ? WHERE id = ?",
                (status, note, time.time(), task_id),
            )
            self._conn.commit()
        return cur.rowcount > 0

    # ---------- journal (undo) ----------
    def add_journal(self, tool: str, summary: str, ops: list[dict[str, Any]],
                    undoable: bool = True) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO journal(tool, summary, ops, undoable, created_at) VALUES (?,?,?,?,?)",
                (tool, summary, json.dumps(ops, ensure_ascii=False), 1 if undoable else 0, time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_journal(self, limit: int = 20, only_undoable: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT id, tool, summary, ops, undoable, undone, created_at FROM journal"
        if only_undoable:
            sql += " WHERE undoable = 1 AND undone = 0"
        sql += " ORDER BY id DESC LIMIT ?"
        with self._lock:
            rows = self._conn.execute(sql, (limit,)).fetchall()
        out = []
        for i, tool, summary, ops, undoable, undone, ts in rows:
            try:
                parsed = json.loads(ops)
            except json.JSONDecodeError:
                parsed = []
            out.append({
                "id": i, "tool": tool, "summary": summary, "ops": parsed,
                "undoable": bool(undoable), "undone": bool(undone),
                "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
            })
        return out

    def mark_journal_undone(self, journal_id: int) -> None:
        with self._lock:
            self._conn.execute("UPDATE journal SET undone = 1 WHERE id = ?", (journal_id,))
            self._conn.commit()

    # ---------- watches ----------
    def add_watch(self, folder: str, pattern: str, action: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO watches(folder, pattern, action, created_at) VALUES (?,?,?,?)",
                (folder, pattern or "*", action, time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_watches(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT id, folder, pattern, action, enabled, fired FROM watches"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
        return [{"id": i, "folder": f, "pattern": p, "action": a, "enabled": bool(e),
                 "fired": int(n)} for i, f, p, a, e, n in rows]

    def set_watch_enabled(self, watch_id: int, enabled: bool) -> bool:
        with self._lock:
            cur = self._conn.execute("UPDATE watches SET enabled = ? WHERE id = ?",
                                     (1 if enabled else 0, watch_id))
            self._conn.commit()
        return cur.rowcount > 0

    def remove_watch(self, watch_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM watches WHERE id = ?", (watch_id,))
            self._conn.execute("DELETE FROM snapshots WHERE watch_id = ?", (watch_id,))
            self._conn.commit()
        return cur.rowcount > 0

    def bump_watch(self, watch_id: int, count: int = 1) -> None:
        with self._lock:
            self._conn.execute("UPDATE watches SET fired = fired + ?, last_scan = ? WHERE id = ?",
                               (count, time.time(), watch_id))
            self._conn.commit()

    def snapshot(self, watch_id: int) -> dict[str, tuple[float, int]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT path, mtime, size FROM snapshots WHERE watch_id = ?", (watch_id,)
            ).fetchall()
        return {p: (m, s) for p, m, s in rows}

    def snapshot_save(self, watch_id: int, path: str, mtime: float, size: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO snapshots(watch_id, path, mtime, size) VALUES (?,?,?,?) "
                "ON CONFLICT(watch_id, path) DO UPDATE SET mtime=excluded.mtime, size=excluded.size",
                (watch_id, path, mtime, size),
            )
            self._conn.commit()

    def snapshot_forget(self, watch_id: int, path: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM snapshots WHERE watch_id = ? AND path = ?",
                               (watch_id, path))
            self._conn.commit()

    # ---------- lessons ----------
    def add_lesson(self, text: str, tags: str = "", score: int = 1) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO lessons(text, tags, score, created_at) VALUES (?,?,?,?)",
                (text.strip()[:600], tags.strip()[:120], int(score), time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_lessons(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, tags, score, uses, created_at FROM lessons "
                "ORDER BY score DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {"id": i, "text": t, "tags": g, "score": s, "uses": u,
             "at": time.strftime("%Y-%m-%d", time.localtime(ts))}
            for i, t, g, s, u, ts in rows
        ]

    def search_lessons(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        needle = f"%{query.strip()}%"
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, text, tags, score, uses, created_at FROM lessons "
                "WHERE text LIKE ? OR tags LIKE ? ORDER BY score DESC, id DESC LIMIT ?",
                (needle, needle, limit),
            ).fetchall()
        return [
            {"id": i, "text": t, "tags": g, "score": s, "uses": u,
             "at": time.strftime("%Y-%m-%d", time.localtime(ts))}
            for i, t, g, s, u, ts in rows
        ]

    def bump_lesson(self, lesson_id: int, delta: int = 1) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE lessons SET score = score + ?, uses = uses + 1 WHERE id = ?",
                (int(delta), lesson_id),
            )
            self._conn.commit()
        return cur.rowcount > 0

    def delete_lesson(self, lesson_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
            self._conn.commit()
        return cur.rowcount > 0

    # ---------- recipes ----------
    def save_recipe(self, name: str, steps: list[dict[str, Any]]) -> int:
        with self._lock:
            self._conn.execute(
                "INSERT INTO recipes(name, steps, created_at) VALUES (?,?,?) "
                "ON CONFLICT(name) DO UPDATE SET steps=excluded.steps",
                (name.strip(), json.dumps(steps, ensure_ascii=False), time.time()),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT id FROM recipes WHERE name = ?", (name.strip(),)).fetchone()
        return int(row[0]) if row else 0

    def get_recipe(self, name: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, name, steps, runs FROM recipes WHERE name = ?", (name.strip(),)
            ).fetchone()
        if not row:
            return None
        try:
            steps = json.loads(row[2])
        except json.JSONDecodeError:
            steps = []
        return {"id": row[0], "name": row[1], "steps": steps, "runs": row[3]}

    def list_recipes(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT id, name, steps, runs FROM recipes ORDER BY name").fetchall()
        out = []
        for i, name, steps, runs in rows:
            try:
                count = len(json.loads(steps))
            except json.JSONDecodeError:
                count = 0
            out.append({"id": i, "name": name, "steps": count, "runs": runs})
        return out

    def delete_recipe(self, name: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM recipes WHERE name = ?", (name.strip(),))
            self._conn.commit()
        return cur.rowcount > 0

    def bump_recipe(self, name: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE recipes SET runs = runs + 1 WHERE name = ?", (name.strip(),))
            self._conn.commit()

    # ---------- schedules ----------
    def add_schedule(self, title: str, prompt: str, when: str, days: str = "daily") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO schedules(title, prompt, time, days, created_at) VALUES (?,?,?,?,?)",
                (title.strip(), prompt.strip(), when.strip(), days.strip() or "daily", time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_schedules(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT id, title, prompt, time, days, enabled, last_run FROM schedules"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY time"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
        return [
            {
                "id": i, "title": t, "prompt": p, "time": when, "days": d,
                "enabled": bool(e), "last_run": float(lr or 0),
            }
            for i, t, p, when, d, e, lr in rows
        ]

    def mark_schedule_run(self, schedule_id: int, stamp: float | None = None) -> None:
        with self._lock:
            self._conn.execute("UPDATE schedules SET last_run = ? WHERE id = ?",
                               (stamp or time.time(), schedule_id))
            self._conn.commit()

    def set_schedule_enabled(self, schedule_id: int, enabled: bool) -> bool:
        with self._lock:
            cur = self._conn.execute("UPDATE schedules SET enabled = ? WHERE id = ?",
                                     (1 if enabled else 0, schedule_id))
            self._conn.commit()
        return cur.rowcount > 0

    def remove_schedule(self, schedule_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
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
