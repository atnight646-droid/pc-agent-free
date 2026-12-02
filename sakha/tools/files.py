"""File system tools: organise, find duplicates, clean junk, disk info."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from ..runtime import cfg
from .registry import B, I, OBJ, S, ARR, tool

CATEGORIES: dict[str, set[str]] = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".heic", ".tif", ".tiff", ".ico", ".raw"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".md", ".epub"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"},
    "Code": {".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".php", ".json", ".xml", ".yml", ".yaml", ".sh", ".bat", ".ps1", ".sql", ".ipynb"},
    "Installers": {".exe", ".msi", ".dmg", ".pkg", ".apk", ".deb", ".rpm", ".appx"},
}

_SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData", "$Recycle.Bin", "System Volume Information"}


def _p(path: str) -> Path:
    p = Path(os.path.expandvars(os.path.expanduser(str(path).strip().strip('"'))))
    if not p.exists():
        raise FileNotFoundError(f"path nei: {p}")
    return p


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _category(suffix: str) -> str:
    s = suffix.lower()
    for name, exts in CATEGORIES.items():
        if s in exts:
            return name
    return "Others"


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    i = 1
    while True:
        cand = dest.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
        i += 1


# ---------------------------------------------------------------- organise
@tool(
    "organize_folder",
    "Sort every loose file inside a folder into category sub-folders "
    "(Images, Documents, Videos, Audio, Archives, Code, Installers, Others). "
    "Use dry_run=true first to preview.",
    OBJ(
        {
            "path": S("Folder to tidy, e.g. C:/Users/At Night/Downloads"),
            "dry_run": B("true = only preview, false = really move files"),
            "recursive": B("also walk sub-folders (default false)"),
        },
        required=["path"],
    ),
)
def organize_folder(path: str, dry_run: bool = False, recursive: bool = False) -> dict[str, Any]:
    root = _p(path)
    if not root.is_dir():
        raise NotADirectoryError(f"folder na: {root}")
    files = [p for p in (root.rglob("*") if recursive else root.iterdir()) if p.is_file()]
    plan: list[dict[str, str]] = []
    counts: dict[str, int] = {}
    moves: list[dict[str, str]] = []
    for f in files:
        cat = _category(f.suffix)
        counts[cat] = counts.get(cat, 0) + 1
        if len(plan) < 40:
            plan.append({"file": f.name, "to": cat})
        if not dry_run:
            dest_dir = root / cat
            dest_dir.mkdir(exist_ok=True)
            try:
                target = _unique(dest_dir / f.name)
                shutil.move(str(f), str(target))
                moves.append({"op": "move", "src": str(f), "dst": str(target)})
            except (OSError, shutil.Error):
                pass
    if moves:
        try:
            from .. import journal

            journal.record("organize_folder", f"{len(moves)} file ke folder e sajano holo ({root.name})", moves)
        except Exception:  # noqa: BLE001
            pass
    return {
        "folder": str(root),
        "files_found": len(files),
        "by_category": counts,
        "moved": 0 if dry_run else len(files),
        "dry_run": dry_run,
        "sample": plan,
    }


# -------------------------------------------------------------- duplicates
def _md5(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


@tool(
    "find_duplicates",
    "Find duplicate files in a folder by size + content hash. "
    "Reports groups and how much space a cleanup would free. Read-only.",
    OBJ(
        {
            "path": S("Folder to scan"),
            "min_size_mb": I("Ignore files smaller than this (default 1 MB)"),
            "limit": I("Max duplicate groups to report (default 30)"),
        },
        required=["path"],
    ),
)
def find_duplicates(path: str, min_size_mb: int = 1, limit: int = 30) -> dict[str, Any]:
    root = _p(path)
    by_size: dict[int, list[Path]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            fp = Path(dirpath) / name
            try:
                size = fp.stat().st_size
            except OSError:
                continue
            if size >= min_size_mb * 1024 * 1024:
                by_size.setdefault(size, []).append(fp)

    groups: list[dict[str, Any]] = []
    wasted = 0
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[str]] = {}
        for fp in paths:
            try:
                by_hash.setdefault(_md5(fp), []).append(str(fp))
            except OSError:
                continue
        for digest, same in by_hash.items():
            if len(same) > 1:
                wasted += size * (len(same) - 1)
                if len(groups) < limit:
                    groups.append({"size": _human(size), "count": len(same), "files": same})
    return {
        "folder": str(root),
        "duplicate_groups": len(groups),
        "wasted": _human(wasted),
        "groups": groups,
    }


# ------------------------------------------------------------- delete junk
@tool(
    "delete_files",
    "Delete files inside a folder that match filters (extension, name, age, size). "
    "DESTRUCTIVE: always call with dry_run=true first and show the list, "
    "then call again with dry_run=false only after the user agrees.",
    OBJ(
        {
            "path": S("Folder to clean"),
            "extensions": ARR("Only these extensions, e.g. ['tmp','log','bak'] (optional)"),
            "name_contains": S("Only files whose name contains this text (optional)"),
            "older_than_days": I("Only files not modified in this many days (0 = ignore)"),
            "min_size_mb": I("Only files at least this big in MB (0 = ignore)"),
            "recursive": B("also walk sub-folders (default true)"),
            "dry_run": B("true = list only, false = delete for real"),
        },
        required=["path"],
    ),
    destructive=True,
)
def delete_files(
    path: str,
    extensions: list[str] | None = None,
    name_contains: str = "",
    older_than_days: int = 0,
    min_size_mb: int = 0,
    recursive: bool = True,
    dry_run: bool = True,
) -> dict[str, Any]:
    root = _p(path)
    exts = {("." + e.strip().lstrip(".")).lower() for e in (extensions or []) if e.strip()}
    if not exts and not name_contains and not older_than_days and not min_size_mb:
        return {"error": "kono filter nei — at least ekta filter dao (extensions / name_contains / older_than_days / min_size_mb)"}

    import time as _t

    cutoff = _t.time() - older_than_days * 86400 if older_than_days else 0
    walker = root.rglob("*") if recursive else root.iterdir()
    hits: list[Path] = []
    for fp in walker:
        try:
            if not fp.is_file():
                continue
            st = fp.stat()
        except OSError:
            continue
        if exts and fp.suffix.lower() not in exts:
            continue
        if name_contains and name_contains.lower() not in fp.name.lower():
            continue
        if cutoff and st.st_mtime > cutoff:
            continue
        if min_size_mb and st.st_size < min_size_mb * 1024 * 1024:
            continue
        hits.append(fp)

    total = sum(f.stat().st_size for f in hits if f.exists())
    deleted, failed = 0, []
    ops: list[dict[str, str]] = []
    if not dry_run:
        try:
            from send2trash import send2trash  # type: ignore

            for fp in hits:
                try:
                    send2trash(str(fp))
                    deleted += 1
                    ops.append({"op": "trash", "path": str(fp)})
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{fp}: {exc}")
        except ImportError:
            for fp in hits:
                try:
                    fp.unlink()
                    deleted += 1
                except OSError as exc:
                    failed.append(f"{fp}: {exc}")

    if ops:
        try:
            from .. import journal

            journal.record("delete_files", f"{len(ops)} file delete kora holo ({root.name})", ops)
        except Exception:  # noqa: BLE001
            pass

    return {
        "folder": str(root),
        "matched": len(hits),
        "size": _human(total),
        "deleted": deleted,
        "failed": failed[:10],
        "dry_run": dry_run,
        "files": [str(f) for f in hits[:60]],
    }


@tool(
    "clean_recycle_bin",
    "Empty the Windows Recycle Bin. DESTRUCTIVE and irreversible.",
    OBJ({}),
    destructive=True,
)
def clean_recycle_bin() -> dict[str, Any]:
    if os.name != "nt":
        return {"error": "Windows only"}
    cmd = ["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {"done": True, "output": (res.stdout or res.stderr or "")[:500]}


@tool(
    "disk_usage",
    "Show total / used / free space of a drive or folder.",
    OBJ({"path": S("Drive or folder, e.g. C:/ (default C:/)")}),
)
def disk_usage(path: str = "C:/") -> dict[str, Any]:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.exists():
        p = Path("C:/") if os.name == "nt" else Path("/")
    u = shutil.disk_usage(str(p))
    return {
        "path": str(p),
        "total": _human(u.total),
        "used": _human(u.used),
        "free": _human(u.free),
        "used_percent": round(u.used / u.total * 100, 1),
    }


@tool(
    "find_large_files",
    "List the biggest files under a folder, biggest first. Read-only.",
    OBJ(
        {
            "path": S("Folder to scan"),
            "min_mb": I("Only files bigger than this many MB (default 200)"),
            "limit": I("How many to return (default 20)"),
        },
        required=["path"],
    ),
)
def find_large_files(path: str, min_mb: int = 200, limit: int = 20) -> dict[str, Any]:
    root = _p(path)
    found: list[tuple[int, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            fp = Path(dirpath) / name
            try:
                size = fp.stat().st_size
            except OSError:
                continue
            if size >= min_mb * 1024 * 1024:
                found.append((size, str(fp)))
    found.sort(reverse=True)
    return {
        "folder": str(root),
        "count": len(found),
        "files": [{"size": _human(s), "path": p} for s, p in found[:limit]],
    }


@tool(
    "list_dir",
    "List files and folders inside a directory with sizes. Read-only.",
    OBJ(
        {
            "path": S("Directory path"),
            "limit": I("Max entries (default 100)"),
        },
        required=["path"],
    ),
)
def list_dir(path: str, limit: int = 100) -> dict[str, Any]:
    root = _p(path)
    entries: list[dict[str, str]] = []
    for item in sorted(root.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:limit]:
        try:
            size = _human(item.stat().st_size) if item.is_file() else "<dir>"
        except OSError:
            size = "?"
        entries.append({"name": item.name, "type": "file" if item.is_file() else "dir", "size": size})
    return {"path": str(root), "count": len(entries), "entries": entries}


# ------------------------------------------------------------ smart organise
def _parse_mapping(text: str) -> dict[str, str]:
    """Pull {"map": {file: folder}} out of whatever the model replied."""
    import json
    import re

    raw = (text or "").strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        raw = raw[start : end + 1]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    mapping = data.get("map") if isinstance(data, dict) else None
    if not isinstance(mapping, dict):
        return {}

    clean: dict[str, str] = {}
    for name, folder in mapping.items():
        folder_name = re.sub(r'[<>:"/\\|?*]', "", str(folder)).strip().strip(".")[:30]
        if not folder_name or folder_name in (".", ".."):
            continue
        clean[str(name)] = folder_name
    return clean


@tool(
    "organize_smart",
    "Sort a folder the clever way: the model reads the file names and groups them into "
    "meaningful folders (Finance, Study, Photos, Client-A...) instead of plain extensions. "
    "Always dry_run=true first.",
    OBJ(
        {
            "path": S("Folder to tidy"),
            "dry_run": B("true = only show the plan (default true)"),
            "max_files": I("How many files to look at (default 40)"),
        },
        required=["path"],
    ),
)
def organize_smart(path: str, dry_run: bool = True, max_files: int = 40) -> dict[str, Any]:
    import json

    root = _p(path)
    if not root.is_dir():
        raise NotADirectoryError(f"folder na: {root}")

    files = [f for f in root.iterdir() if f.is_file()][: max(1, min(max_files, 200))]
    if not files:
        return {"folder": str(root), "files": 0, "note": "kono file nei"}

    from ..runtime import llm

    names = [f.name for f in files]
    try:
        reply = llm().chat(
            [{"role": "user", "text": json.dumps(names, ensure_ascii=False)}],
            system=(
                "You group files into folders by meaning. Reply ONLY with JSON of the shape "
                '{"map": {"<exact file name>": "<short folder name>"}}. '
                "3-6 folders maximum, folder names 1-2 words, no slashes."
            ),
            temperature=0.2,
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": f"model fail: {exc}"}

    mapping = _parse_mapping(reply.get("text") or "")
    if not mapping:
        return {"error": "plan bujhlam na", "raw": (reply.get("text") or "")[:300]}

    planned = {f.name: mapping.get(f.name) for f in files if mapping.get(f.name)}
    folders = sorted({v for v in planned.values() if v})
    moves: list[dict[str, str]] = []
    if not dry_run:
        for f in files:
            folder = planned.get(f.name)
            if not folder:
                continue
            dest_dir = root / folder
            dest_dir.mkdir(exist_ok=True)
            try:
                target = _unique(dest_dir / f.name)
                shutil.move(str(f), str(target))
                moves.append({"op": "move", "src": str(f), "dst": str(target)})
            except (OSError, shutil.Error):
                pass
        if moves:
            try:
                from .. import journal

                journal.record("organize_smart",
                               f"{len(moves)} file ke {len(folders)} folder e sajao holo",
                               moves)
            except Exception:  # noqa: BLE001
                pass

    return {
        "folder": str(root),
        "files": len(files),
        "folders": folders,
        "moved": len(moves),
        "dry_run": dry_run,
        "plan": [{"file": name, "to": folder} for name, folder in list(planned.items())[:40]],
        "skipped": [f.name for f in files if not planned.get(f.name)],
    }
