"""Everyday extras: file search, zip, clipboard, screenshots, reminders."""
from __future__ import annotations

import itertools
import os
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

from ..runtime import notify
from .files import _SKIP_DIRS, _human, _p
from .registry import B, I, OBJ, S, tool

# ------------------------------------------------------------------ search
@tool(
    "search_files",
    "Find files on this PC by name, extension or size. Read-only.",
    OBJ(
        {
            "path": S("Folder to search in, e.g. C:/Users/me"),
            "name_contains": S("Text that must appear in the file name (optional)"),
            "extension": S("Extension without dot, e.g. pdf (optional)"),
            "min_mb": I("Only files at least this big (0 = ignore)"),
            "max_depth": I("How many folder levels deep (default 4)"),
            "limit": I("Max results (default 40)"),
        },
        required=["path"],
    ),
)
def search_files(
    path: str,
    name_contains: str = "",
    extension: str = "",
    min_mb: int = 0,
    max_depth: int = 4,
    limit: int = 40,
) -> dict[str, Any]:
    root = _p(path)
    ext = ("." + extension.strip().lstrip(".")).lower() if extension.strip() else ""
    needle = name_contains.strip().lower()
    base_depth = len(root.parts)
    hits: list[dict[str, str]] = []

    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        if len(here.parts) - base_depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for name in filenames:
            if needle and needle not in name.lower():
                continue
            if ext and not name.lower().endswith(ext):
                continue
            fp = here / name
            try:
                size = fp.stat().st_size
            except OSError:
                continue
            if min_mb and size < min_mb * 1024 * 1024:
                continue
            hits.append({"name": name, "path": str(fp), "size": _human(size)})
            if len(hits) >= limit:
                return {"folder": str(root), "count": len(hits), "results": hits, "truncated": True}

    return {"folder": str(root), "count": len(hits), "results": hits, "truncated": False}


@tool(
    "file_info",
    "Show details about a file or folder: size, dates, and how many files it holds.",
    OBJ({"path": S("File or folder path")}, required=["path"]),
)
def file_info(path: str) -> dict[str, Any]:
    p = _p(path)
    st = p.stat()
    info: dict[str, Any] = {
        "path": str(p),
        "kind": "folder" if p.is_dir() else "file",
        "size": _human(st.st_size),
        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
        "created": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_ctime)),
    }
    if p.is_dir():
        total, count = 0, 0
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for name in filenames:
                try:
                    total += (Path(dirpath) / name).stat().st_size
                    count += 1
                except OSError:
                    pass
        info["files_inside"] = count
        info["total_size"] = _human(total)
    return info


# --------------------------------------------------------------------- zip
@tool(
    "zip_folder",
    "Zip a folder (or a single file) into an archive next to it.",
    OBJ(
        {
            "path": S("Folder or file to compress"),
            "dest": S("Output .zip path (optional, default: next to the source)"),
        },
        required=["path"],
    ),
)
def zip_folder(path: str, dest: str = "") -> dict[str, Any]:
    src = _p(path)
    out = Path(os.path.expandvars(os.path.expanduser(dest))) if dest else src.with_suffix(".zip")
    if src.is_dir():
        base = shutil.make_archive(str(out.with_suffix("")), "zip", root_dir=str(src))
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(src, src.name)
        base = str(out)
    size = Path(base).stat().st_size
    try:
        from .. import journal

        journal.record("zip_folder", f"zip banano holo: {Path(base).name}",
                       [{"op": "delete", "path": base}])
    except Exception:  # noqa: BLE001
        pass
    return {"archive": base, "size": _human(size)}


@tool(
    "unzip",
    "Extract a .zip archive into a folder.",
    OBJ(
        {
            "archive": S("Path to the .zip file"),
            "dest": S("Folder to extract into (optional, default: beside the zip)"),
        },
        required=["archive"],
    ),
)
def unzip(archive: str, dest: str = "") -> dict[str, Any]:
    src = _p(archive)
    target = Path(os.path.expandvars(os.path.expanduser(dest))) if dest else src.with_suffix("")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src) as z:
        bad = [n for n in z.namelist() if n.startswith("/") or ".." in Path(n).parts]
        if bad:
            return {"error": "archive e unsafe path ache, extract korlam na", "paths": bad[:5]}
        z.extractall(target)
        count = len(z.namelist())
    return {"extracted_to": str(target), "entries": count}


# ---------------------------------------------------------------- open it
@tool(
    "open_path",
    "Open a file or folder in Windows Explorer / the default app.",
    OBJ({"path": S("File or folder to open")}, required=["path"]),
)
def open_path(path: str) -> dict[str, Any]:
    p = Path(os.path.expandvars(os.path.expanduser(path.strip().strip('"'))))
    if not p.exists():
        return {"error": f"path nei: {p}"}
    try:
        if os.name == "nt":
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif os.name == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    return {"opened": str(p)}


# --------------------------------------------------------------- clipboard
def _clipboard_get() -> str:
    if os.name == "nt":
        res = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                             capture_output=True, text=True, timeout=30)
        return res.stdout
    if os.name == "darwin":
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=30).stdout
    for cmd in (["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
        except FileNotFoundError:
            continue
    raise RuntimeError("clipboard tool nei (xclip install koro)")


def _clipboard_set(text: str) -> None:
    if os.name == "nt":
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                       input=text, capture_output=True, text=True, timeout=30)
        return
    if os.name == "darwin":
        subprocess.run(["pbcopy"], input=text, text=True, timeout=30)
        return
    for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        try:
            subprocess.run(cmd, input=text, text=True, timeout=30)
            return
        except FileNotFoundError:
            continue
    raise RuntimeError("clipboard tool nei (xclip install koro)")


@tool(
    "clipboard_get",
    "Read the current clipboard text on this PC.",
    OBJ({"max_chars": I("Max characters to return (default 4000)")}),
)
def clipboard_get(max_chars: int = 4000) -> dict[str, Any]:
    text = _clipboard_get()
    return {"text": text[:max_chars], "length": len(text), "truncated": len(text) > max_chars}


@tool(
    "clipboard_set",
    "Put text on the clipboard so the user can paste it anywhere.",
    OBJ({"text": S("Text to copy")}, required=["text"]),
)
def clipboard_set(text: str) -> dict[str, Any]:
    _clipboard_set(text)
    return {"copied": len(text), "preview": text[:120]}


# -------------------------------------------------------------- screenshot
@tool(
    "screenshot_screen",
    "Take a screenshot of the whole screen and save it on this PC.",
    OBJ({"path": S("Where to save the PNG (optional)")}),
)
def screenshot_screen(path: str = "") -> dict[str, Any]:
    try:
        from PIL import ImageGrab
    except ImportError:
        return {"error": "Pillow nei: pip install Pillow"}
    if not path:
        from ..config import app_dir

        shots = app_dir() / "screenshots"
        shots.mkdir(parents=True, exist_ok=True)
        path = str(shots / f"screen-{time.strftime('%Y%m%d-%H%M%S')}.png")
    try:
        img = ImageGrab.grab()
        img.save(path)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"screenshot fail: {exc}"}
    return {"saved": path, "size": _human(Path(path).stat().st_size)}


# --------------------------------------------------------------- reminders
_reminders: dict[int, dict[str, Any]] = {}
_ids = itertools.count(1)
_lock = threading.Lock()


def _fire(rid: int, text: str) -> None:
    with _lock:
        _reminders.pop(rid, None)
    notify(f"Reminder: {text}")


@tool(
    "set_reminder",
    "Remind the user about something after N minutes (the bot pops the message on screen).",
    OBJ(
        {
            "text": S("What to remind"),
            "minutes": I("How many minutes from now (default 10)"),
        },
        required=["text"],
    ),
)
def set_reminder(text: str, minutes: int = 10) -> dict[str, Any]:
    minutes = max(1, int(minutes))
    rid = next(_ids)
    timer = threading.Timer(minutes * 60, _fire, args=(rid, text))
    timer.daemon = True
    with _lock:
        _reminders[rid] = {"text": text, "at": time.time() + minutes * 60, "timer": timer}
    timer.start()
    return {"id": rid, "text": text, "in_minutes": minutes}


@tool(
    "list_reminders",
    "List the reminders that are still waiting.",
    OBJ({}),
)
def list_reminders() -> dict[str, Any]:
    with _lock:
        items = [
            {
                "id": rid,
                "text": r["text"],
                "due": time.strftime("%H:%M", time.localtime(r["at"])),
                "minutes_left": max(0, round((r["at"] - time.time()) / 60)),
            }
            for rid, r in _reminders.items()
        ]
    return {"reminders": items, "count": len(items)}


@tool(
    "cancel_reminders",
    "Cancel every pending reminder.",
    OBJ({}),
)
def cancel_reminders() -> dict[str, Any]:
    with _lock:
        count = len(_reminders)
        for r in _reminders.values():
            r["timer"].cancel()
        _reminders.clear()
    return {"cancelled": count}
