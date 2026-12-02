"""Folder watcher: "when a file lands in Downloads, do this".

Polling based (no extra dependency, no admin rights). A rule is a folder, a
glob pattern and an action - either a plain instruction for the agent or one of
the built-in actions (``sort`` moves the file into its category folder).

The first scan of a rule only records what is already there, so turning a rule
on never floods you with work for old files.
"""
from __future__ import annotations

import fnmatch
import threading
import time
from pathlib import Path
from typing import Any, Callable

BUILTIN = {"sort", "zip", "ignore"}


def matches(name: str, pattern: str) -> bool:
    pattern = (pattern or "*").strip() or "*"
    return any(fnmatch.fnmatch(name.lower(), part.strip().lower())
               for part in pattern.split(",") if part.strip())


def scan_folder(folder: str, pattern: str) -> dict[str, tuple[float, int]]:
    """{path: (mtime, size)} for the files that match now."""
    root = Path(folder)
    found: dict[str, tuple[float, int]] = {}
    if not root.is_dir():
        return found
    try:
        for item in root.iterdir():
            if not item.is_file() or not matches(item.name, pattern):
                continue
            try:
                stat = item.stat()
            except OSError:
                continue
            found[str(item)] = (stat.st_mtime, stat.st_size)
    except OSError:
        pass
    return found


class Watcher:
    """Background loop that fires a callback for every new matching file."""

    def __init__(
        self,
        memory: Any,
        on_new_file: Callable[[dict[str, Any], str], None],
        interval: float = 15.0,
    ) -> None:
        self.memory = memory
        self.on_new_file = on_new_file
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.seen: list[str] = []

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="sakha-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.scan_once()
            except Exception:  # noqa: BLE001 - a watcher must never die
                pass
            self._stop.wait(self.interval)

    def scan_once(self) -> list[dict[str, Any]]:
        """One pass over every enabled rule. Returns the files it fired for."""
        fired: list[dict[str, Any]] = []
        for rule in self.memory.list_watches(enabled_only=True):
            watch_id = int(rule["id"])
            current = scan_folder(rule["folder"], rule["pattern"])
            known = self.memory.snapshot(watch_id)

            if not known:
                # first sight of this rule: remember, do not fire
                for path, (mtime, size) in current.items():
                    self.memory.snapshot_save(watch_id, path, mtime, size)
                continue

            new_paths = [p for p in current if p not in known]
            changed = [p for p in current if p in known and current[p] != known[p]]
            gone = [p for p in known if p not in current]

            for path in gone:
                self.memory.snapshot_forget(watch_id, path)

            for path in new_paths + changed:
                mtime, size = current[path]
                self.memory.snapshot_save(watch_id, path, mtime, size)
                self.seen.append(path)
                fired.append({"rule": rule, "path": path})
                try:
                    self.on_new_file(rule, path)
                except Exception:  # noqa: BLE001
                    pass

            if new_paths or changed:
                self.memory.bump_watch(watch_id, len(new_paths) + len(changed))
        return fired
