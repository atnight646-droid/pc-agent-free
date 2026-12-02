"""The undo journal.

Every tool that changes files records the *inverse* operation at the moment it
runs, so undo is exact instead of a guess:

    organize_folder -> [{"op": "move", "src": ..., "dst": ...}, ...]
    delete_files    -> [{"op": "trash", "path": ...}, ...]
    zip_folder      -> [{"op": "delete", "path": "<the new zip>"}]

``undo()`` walks those operations backwards. Anything that cannot be reversed
(a permanent delete on a non-Windows box) is reported, never silently skipped.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .runtime import memory


def record(tool: str, summary: str, ops: list[dict[str, Any]], undoable: bool = True) -> int:
    """Store how to reverse *tool*. Returns the journal id."""
    try:
        return memory().add_journal(tool, summary, ops, undoable)
    except Exception:  # noqa: BLE001 - the journal must never break a tool
        return 0


def last_undoable() -> dict[str, Any] | None:
    entries = memory().list_journal(limit=5, only_undoable=True)
    return entries[0] if entries else None


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    index = 1
    while True:
        candidate = dest.with_name(f"{stem} (undo {index}){suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def restore_from_recycle(paths: list[str]) -> tuple[list[str], list[str]]:
    """Put files back from the Windows Recycle Bin (best effort)."""
    if os.name != "nt" or not paths:
        return [], list(paths)

    script = """
$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(0xA)
$names = @(%s)
$done = @()
foreach ($item in $bin.Items()) {
  if ($names -contains $item.Name) {
    try { $item.InvokeVerb('undelete'); $done += $item.Name } catch { }
  }
}
$done | ForEach-Object { Write-Output $_ }
""" % ",".join("'" + Path(p).name.replace("'", "''") + "'" for p in paths)

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return [], list(paths)

    restored = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    failed = [p for p in paths if Path(p).name not in restored]
    return restored, failed


def _undo_op(op: dict[str, Any]) -> tuple[bool, str]:
    kind = op.get("op")
    try:
        if kind == "move":
            src, dst = Path(op["dst"]), Path(op["src"])
            if not src.exists():
                return False, f"nei: {src}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(_unique(dst)))
            return True, f"ferot: {dst.name}"
        if kind == "delete":
            path = Path(op["path"])
            if path.exists():
                path.unlink()
                return True, f"muchechi: {path.name}"
            return True, "agei nei"
        if kind == "write":
            path = Path(op["path"])
            if path.exists():
                path.unlink()
                return True, f"muchechi: {path.name}"
            return True, "agei nei"
        if kind == "trash":
            restored, failed = restore_from_recycle([op["path"]])
            return (bool(restored), f"recycle theke ferot: {Path(op['path']).name}"
                    if restored else f"recycle theke ferot hoyni: {Path(op['path']).name}")
        return False, f"op bujhlam na: {kind}"
    except (OSError, KeyError) as exc:
        return False, f"{kind}: {exc}"


def undo(journal_id: int | None = None) -> dict[str, Any]:
    """Undo one journal entry (the last undoable one by default)."""
    entries = memory().list_journal(limit=50, only_undoable=True)
    if journal_id is not None:
        entries = [e for e in entries if e["id"] == journal_id]
    if not entries:
        return {"error": "undo korar moto kichu nei"}

    entry = entries[0]
    done: list[str] = []
    failed: list[str] = []
    for op in reversed(entry["ops"]):
        ok, note = _undo_op(op)
        (done if ok else failed).append(note)

    if done and not failed:
        memory().mark_journal_undone(entry["id"])

    return {
        "journal_id": entry["id"],
        "tool": entry["tool"],
        "summary": entry["summary"],
        "restored": done,
        "failed": failed,
        "complete": not failed,
    }
