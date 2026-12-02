"""Local document index: ask questions about your own files, offline.

Text is extracted with the same readers the tools use (PDF, Word, Excel,
PowerPoint, plain text), split into overlapping chunks, and stored in SQLite
with FTS5 so search is instant and stays on your machine.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from .memory import Memory

TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".log", ".json", ".yaml", ".yml", ".csv", ".tsv",
    ".py", ".js", ".ts", ".html", ".css", ".sql", ".sh", ".bat", ".ini", ".cfg",
}
OFFICE_SUFFIXES = {".pdf", ".docx", ".xlsx", ".pptx"}
CHUNK = 1200
OVERLAP = 150
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData",
             "$Recycle.Bin", "System Volume Information", ".cache"}


def _extract(path: Path) -> str:
    """Best effort text of one file."""
    suffix = path.suffix.lower()
    try:
        if suffix in TEXT_SUFFIXES:
            return path.read_text(encoding="utf-8", errors="replace")
        if suffix == ".pdf":
            import fitz

            doc = fitz.open(str(path))
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
            return text
        if suffix == ".docx":
            import docx

            document = docx.Document(str(path))
            parts = [p.text for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            return "\n".join(parts)
        if suffix == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
            chunks: list[str] = []
            for sheet in wb.worksheets:
                chunks.append(f"sheet {sheet.title}")
                for index, row in enumerate(sheet.iter_rows(values_only=True)):
                    if index > 300:
                        break
                    cells = ["" if c is None else str(c) for c in row]
                    if any(cells):
                        chunks.append(" | ".join(cells))
            wb.close()
            return "\n".join(chunks)
        if suffix == ".pptx":
            from pptx import Presentation

            prs = Presentation(str(path))
            chunks = []
            for i, slide in enumerate(prs.slides, start=1):
                chunks.append(f"slide {i}")
                for shape in slide.shapes:
                    if shape.has_text_frame and shape.text_frame.text.strip():
                        chunks.append(shape.text_frame.text.strip())
            return "\n".join(chunks)
    except Exception:  # noqa: BLE001 - one bad file must not stop the index
        return ""
    return ""


def chunks_of(text: str, size: int = CHUNK, overlap: int = OVERLAP) -> list[str]:
    clean = re.sub(r"[ \t]+", " ", text).strip()
    if not clean:
        return []
    out: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + size)
        if end < len(clean):
            cut = clean.rfind("\n", start + size // 2, end)
            if cut > 0:
                end = cut
        out.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return [c for c in out if len(c) > 20]


class Index:
    """The document index, stored in the same SQLite file as everything else."""

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self._ready = False

    def _conn(self):
        conn = self.memory._conn  # noqa: SLF001 - same file, one lock
        if not self._ready:
            with self.memory._lock:  # noqa: SLF001
                conn.executescript("""
                CREATE TABLE IF NOT EXISTS doc_meta (
                    path TEXT PRIMARY KEY,
                    mtime REAL NOT NULL,
                    size INTEGER NOT NULL,
                    chunks INTEGER NOT NULL,
                    indexed_at REAL NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(
                    path, title, body, tokenize = 'unicode61'
                );
                """)
                conn.commit()
            self._ready = True
        return conn

    # ------------------------------------------------------------------
    def add_file(self, path: Path) -> dict[str, Any]:
        text = _extract(path)
        pieces = chunks_of(text)
        conn = self._conn()
        with self.memory._lock:  # noqa: SLF001
            conn.execute("DELETE FROM doc_fts WHERE path = ?", (str(path),))
            for piece in pieces:
                conn.execute(
                    "INSERT INTO doc_fts(path, title, body) VALUES (?,?,?)",
                    (str(path), path.name, piece),
                )
            stat = path.stat()
            conn.execute(
                "INSERT INTO doc_meta(path, mtime, size, chunks, indexed_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, size=excluded.size, "
                "chunks=excluded.chunks, indexed_at=excluded.indexed_at",
                (str(path), stat.st_mtime, stat.st_size, len(pieces), time.time()),
            )
            conn.commit()
        return {"path": str(path), "chunks": len(pieces), "chars": len(text)}

    def index_folder(self, folder: str, max_files: int = 500,
                     rebuild: bool = False) -> dict[str, Any]:
        root = Path(os.path.expandvars(os.path.expanduser(folder)))
        if not root.is_dir():
            return {"error": f"folder nei: {root}"}

        indexed, skipped, failed = 0, 0, 0
        chunks = 0
        if rebuild:
            self.clear()

        known = self._known()
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if indexed >= max_files:
                    break
                path = Path(dirpath) / name
                if path.suffix.lower() not in (TEXT_SUFFIXES | OFFICE_SUFFIXES):
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if stat.st_size > 25 * 1024 * 1024:
                    skipped += 1
                    continue
                stamp = known.get(str(path))
                if stamp and stamp[0] == stat.st_mtime and stamp[1] == stat.st_size:
                    skipped += 1
                    continue
                result = self.add_file(path)
                if result["chunks"]:
                    indexed += 1
                    chunks += result["chunks"]
                else:
                    failed += 1

        return {
            "folder": str(root),
            "indexed": indexed,
            "skipped_unchanged": skipped,
            "no_text": failed,
            "chunks_added": chunks,
            "total_docs": self.stats()["documents"],
        }

    def _known(self) -> dict[str, tuple[float, int]]:
        conn = self._conn()
        with self.memory._lock:  # noqa: SLF001
            rows = conn.execute("SELECT path, mtime, size FROM doc_meta").fetchall()
        return {p: (m, s) for p, m, s in rows}

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        words = [w for w in re.split(r"\W+", query) if len(w) > 1]
        if not words:
            return []
        conn = self._conn()
        match = " OR ".join(f'"{w}"' for w in words[:12])
        with self.memory._lock:  # noqa: SLF001
            try:
                rows = conn.execute(
                    "SELECT path, title, snippet(doc_fts, 2, '[', ']', ' … ', 14) AS snip, "
                    "bm25(doc_fts) AS score FROM doc_fts WHERE doc_fts MATCH ? "
                    "ORDER BY score LIMIT ?",
                    (match, limit),
                ).fetchall()
            except Exception:  # noqa: BLE001 - fall back to a plain scan
                rows = conn.execute(
                    "SELECT path, title, substr(body, 1, 240) AS snip, 0 AS score "
                    "FROM doc_fts WHERE body LIKE ? LIMIT ?",
                    (f"%{words[0]}%", limit),
                ).fetchall()
        return [
            {"path": r[0], "title": r[1], "snippet": r[2], "score": round(float(r[3] or 0), 4)}
            for r in rows
        ]

    def stats(self) -> dict[str, Any]:
        conn = self._conn()
        with self.memory._lock:  # noqa: SLF001
            docs = conn.execute("SELECT COUNT(*), COALESCE(SUM(chunks),0) FROM doc_meta").fetchone()
            last = conn.execute("SELECT MAX(indexed_at) FROM doc_meta").fetchone()[0]
        return {
            "documents": int(docs[0]),
            "chunks": int(docs[1]),
            "last_indexed": time.strftime("%Y-%m-%d %H:%M", time.localtime(last)) if last else "",
        }

    def clear(self) -> int:
        conn = self._conn()
        with self.memory._lock:  # noqa: SLF001
            count = conn.execute("SELECT COUNT(*) FROM doc_meta").fetchone()[0]
            conn.execute("DELETE FROM doc_fts")
            conn.execute("DELETE FROM doc_meta")
            conn.commit()
        return int(count)


_index: Index | None = None


def get_index(memory: Memory | None = None) -> Index:
    """One index per process, reusing the runtime memory by default."""
    global _index
    if _index is None:
        from .runtime import memory as runtime_memory

        _index = Index(memory or runtime_memory())
    return _index
