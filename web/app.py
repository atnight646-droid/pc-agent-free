"""Sakha website backend: landing page, comments, likes, reviews, installer.

One small Flask app, one SQLite file, no build step. Deploy it on Render (see
``render.yaml``) or run it locally::

    pip install -r web/requirements.txt
    python web/app.py

Environment variables
---------------------
SAKHA_DB        path to the sqlite file (default: web/data/site.db)
SAKHA_ZIP_URL   where the "Download ZIP" button points
SAKHA_REPO_URL  the GitHub repo link shown on the page
SAKHA_ADMIN     if set, /api/moderation works with ?token=<this value>
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from flask import Flask, g, jsonify, redirect, request, send_from_directory

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
DB_PATH = Path(os.environ.get("SAKHA_DB") or (BASE / "data" / "site.db"))
ZIP_URL = os.environ.get(
    "SAKHA_ZIP_URL",
    "https://github.com/atnight646-droid/pc-agent-free/archive/refs/heads/main.zip",
)
SETUP_URL = os.environ.get(
    "SAKHA_SETUP_URL",
    "https://github.com/atnight646-droid/pc-agent-free/releases/latest/download/SakhaSetup.exe",
)
REPO_URL = os.environ.get("SAKHA_REPO_URL", "https://github.com/atnight646-droid/pc-agent-free")

MAX_NAME = 40
MAX_TEXT = 1500
RATE_LIMIT = 6          # posts
RATE_WINDOW = 600       # seconds

SCHEMA = """
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    rating INTEGER NOT NULL,
    text TEXT NOT NULL,
    likes INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS likes (
    kind TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    ip_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (kind, target_id, ip_hash)
);
"""

app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
app.config["JSON_SORT_KEYS"] = False

_rate_lock = threading.Lock()
_rate: dict[str, list[float]] = {}


# ------------------------------------------------------------------ db
def _connect() -> sqlite3.Connection:
    """Open the database, falling back to a writable place if the first path fails.

    A read-only or missing folder is the usual reason a fresh deploy answers 502,
    so instead of crashing we try a few sane locations in order.
    """
    candidates = [DB_PATH, BASE / "data" / "site.db", Path(tempfile.gettempdir()) / "sakha-site.db"]
    last_error: Exception | None = None
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(path), timeout=10)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL")
            except sqlite3.Error:
                pass  # some network filesystems refuse WAL; the app still works
            conn.executescript(SCHEMA)
            conn.commit()
            return conn
        except (OSError, sqlite3.Error) as exc:
            last_error = exc
            continue
    raise RuntimeError(f"kono writable database path pai ni: {last_error}")


def db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = _connect()
    return g.db


@app.teardown_appcontext
def _close_db(_exc: BaseException | None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


# --------------------------------------------------------------- helpers
def _clean(value: Any, limit: int) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    text = re.sub(r"https?://\S+|www\.\S+", "[link removed]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _ip_hash() -> str:
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "?").split(",")[0].strip()
    return hashlib.sha256((ip + "|sakha").encode("utf-8")).hexdigest()[:32]


def _rate_ok() -> bool:
    key = _ip_hash()
    now = time.time()
    with _rate_lock:
        stamps = [t for t in _rate.get(key, []) if now - t < RATE_WINDOW]
        if len(stamps) >= RATE_LIMIT:
            _rate[key] = stamps
            return False
        stamps.append(now)
        _rate[key] = stamps
        if len(_rate) > 5000:  # keep the dict from growing forever
            for old in [k for k, v in _rate.items() if not v or now - v[-1] > RATE_WINDOW][:1000]:
                _rate.pop(old, None)
    return True


def _row(item: sqlite3.Row) -> dict[str, Any]:
    data = dict(item)
    data["ago"] = _ago(data.get("created_at", 0))
    data.pop("created_at", None)
    return data


def _ago(stamp: float) -> str:
    delta = max(0, int(time.time() - stamp))
    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{delta // 60} min ago"
    if delta < 86400:
        return f"{delta // 3600} h ago"
    return f"{delta // 86400} d ago"


# ----------------------------------------------------------------- pages
@app.get("/")
def index():
    return send_from_directory(str(STATIC), "index.html")


@app.get("/healthz")
def healthz():
    return {"ok": True, "time": time.time()}


@app.get("/download")
def download():
    return redirect(ZIP_URL, code=302)


@app.get("/setup")
def setup():
    """The real installer: double-click, Next, Install."""
    return redirect(SETUP_URL, code=302)


@app.get("/install.ps1")
def installer():
    return send_from_directory(str(STATIC), "install.ps1", mimetype="text/plain")


@app.get("/api/meta")
def meta():
    return {"repo": REPO_URL, "zip": ZIP_URL, "setup": SETUP_URL, "name": "Sakha", "version": "7.0.0"}


# -------------------------------------------------------------- comments
@app.get("/api/comments")
def list_comments():
    limit = max(1, min(int(request.args.get("limit", 50)), 200))
    rows = db().execute(
        "SELECT id, name, text, likes, created_at FROM comments "
        "WHERE hidden = 0 ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return jsonify({"comments": [_row(r) for r in rows], "count": len(rows)})


@app.post("/api/comments")
def add_comment():
    if not _rate_ok():
        return jsonify({"error": "ektu dhire - onek gulo post hoye geche. 10 minute por chesta koro."}), 429
    payload = request.get_json(silent=True) or request.form
    name = _clean(payload.get("name") or "Anonymous", MAX_NAME) or "Anonymous"
    text = _clean(payload.get("text"), MAX_TEXT)
    if len(text) < 2:
        return jsonify({"error": "comment ta khub choto"}), 400
    cur = db().execute(
        "INSERT INTO comments(name, text, created_at) VALUES (?,?,?)",
        (name, text, time.time()),
    )
    db().commit()
    row = db().execute(
        "SELECT id, name, text, likes, created_at FROM comments WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return jsonify({"comment": _row(row)}), 201


@app.post("/api/comments/<int:comment_id>/like")
def like_comment(comment_id: int):
    return _like("comment", "comments", comment_id)


# --------------------------------------------------------------- reviews
@app.get("/api/reviews")
def list_reviews():
    limit = max(1, min(int(request.args.get("limit", 50)), 200))
    rows = db().execute(
        "SELECT id, name, rating, text, likes, created_at FROM reviews "
        "WHERE hidden = 0 ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return jsonify({"reviews": [_row(r) for r in rows], "count": len(rows)})


@app.post("/api/reviews")
def add_review():
    if not _rate_ok():
        return jsonify({"error": "ektu dhire - onek gulo post hoye geche. 10 minute por chesta koro."}), 429
    payload = request.get_json(silent=True) or request.form
    name = _clean(payload.get("name") or "Anonymous", MAX_NAME) or "Anonymous"
    text = _clean(payload.get("text"), MAX_TEXT)
    try:
        rating = int(payload.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return jsonify({"error": "rating 1 theke 5 er moddhe dao"}), 400
    if len(text) < 2:
        return jsonify({"error": "review ta khub choto"}), 400
    cur = db().execute(
        "INSERT INTO reviews(name, rating, text, created_at) VALUES (?,?,?,?)",
        (name, rating, text, time.time()),
    )
    db().commit()
    row = db().execute(
        "SELECT id, name, rating, text, likes, created_at FROM reviews WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return jsonify({"review": _row(row)}), 201


@app.post("/api/reviews/<int:review_id>/like")
def like_review(review_id: int):
    return _like("review", "reviews", review_id)


# ------------------------------------------------------------ shared like
def _like(kind: str, table: str, target_id: int):
    conn = db()
    exists = conn.execute(f"SELECT id, likes FROM {table} WHERE id = ? AND hidden = 0",
                          (target_id,)).fetchone()
    if not exists:
        return jsonify({"error": "pai ni"}), 404
    cur = conn.execute(
        "INSERT OR IGNORE INTO likes(kind, target_id, ip_hash, created_at) VALUES (?,?,?,?)",
        (kind, target_id, _ip_hash(), time.time()),
    )
    counted = cur.rowcount == 1
    if counted:
        conn.execute(f"UPDATE {table} SET likes = likes + 1 WHERE id = ?", (target_id,))
    conn.commit()
    likes = conn.execute(f"SELECT likes FROM {table} WHERE id = ?", (target_id,)).fetchone()["likes"]
    return jsonify({"likes": likes, "counted": counted})


# ------------------------------------------------------------------ stats
@app.get("/api/stats")
def stats():
    conn = db()
    comments = conn.execute("SELECT COUNT(*) c FROM comments WHERE hidden = 0").fetchone()["c"]
    reviews = conn.execute("SELECT COUNT(*) c FROM reviews WHERE hidden = 0").fetchone()["c"]
    avg = conn.execute("SELECT AVG(rating) a FROM reviews WHERE hidden = 0").fetchone()["a"]
    likes = conn.execute("SELECT COUNT(*) c FROM likes").fetchone()["c"]
    return jsonify({
        "comments": comments,
        "reviews": reviews,
        "likes": likes,
        "average_rating": round(float(avg), 2) if avg else 0.0,
    })


# ------------------------------------------------------------ moderation
@app.post("/api/moderation")
def moderation():
    token = os.environ.get("SAKHA_ADMIN")
    if not token or request.args.get("token") != token:
        return jsonify({"error": "forbidden"}), 403
    payload = request.get_json(silent=True) or {}
    kind = payload.get("kind")
    if kind not in ("comments", "reviews"):
        return jsonify({"error": "kind must be comments or reviews"}), 400
    hidden = 1 if payload.get("hidden", True) else 0
    db().execute(f"UPDATE {kind} SET hidden = ? WHERE id = ?", (hidden, int(payload.get("id", 0))))
    db().commit()
    return jsonify({"ok": True, "kind": kind, "id": payload.get("id"), "hidden": bool(hidden)})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=bool(os.environ.get("SAKHA_DEBUG")))
