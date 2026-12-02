"""Team mode: several independent jobs at the same time.

Each task gets its own agent turn in its own thread, so a "do these four things"
request does not run one after another. A merge step then folds the answers into
one reply.

Safety: the workers are created with confirmation turned **off**, which means a
team task cannot delete, uninstall or empty anything - those still have to go
through the normal single-agent path where the user is asked.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable


class Team:
    def __init__(
        self,
        ask_factory: Callable[[], Callable[[str], str]],
        merge_fn: Callable[[list[str], list[str]], str] | None = None,
        notify: Callable[[str], None] | None = None,
        max_workers: int = 3,
    ) -> None:
        self.ask_factory = ask_factory
        self.merge_fn = merge_fn or _default_merge
        self.notify = notify or (lambda _m: None)
        self.max_workers = max(1, min(int(max_workers or 3), 5))

    # ------------------------------------------------------------------
    def run(self, tasks: list[str], merge: bool = True, timeout: float = 240.0) -> dict[str, Any]:
        clean = [str(t).strip() for t in (tasks or []) if str(t).strip()][: self.max_workers]
        if not clean:
            return {"error": "kono task nei"}

        started = time.time()
        results: list[dict[str, Any]] = [{} for _ in clean]
        lock = threading.Lock()

        def worker(index: int, text: str) -> None:
            self.notify(f"team {index + 1}/{len(clean)}: {text[:70]}")
            try:
                ask = self.ask_factory()
                answer = ask(text)
            except Exception as exc:  # noqa: BLE001
                answer = f"[error] {exc}"
            with lock:
                results[index] = {"task": text, "answer": (answer or "")[:1500]}

        threads = [
            threading.Thread(target=worker, args=(i, text), daemon=True)
            for i, text in enumerate(clean)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout)

        done = [r for r in results if r]
        merged = ""
        if merge and len(done) > 1:
            try:
                merged = self.merge_fn([r["task"] for r in done], [r["answer"] for r in done])
            except Exception as exc:  # noqa: BLE001
                merged = f"[merge fail] {exc}"

        return {
            "tasks": len(clean),
            "finished": len(done),
            "seconds": round(time.time() - started, 1),
            "results": done,
            "merged": merged,
        }


def _default_merge(tasks: list[str], answers: list[str]) -> str:
    parts = [f"- {task}: {answer}" for task, answer in zip(tasks, answers)]
    return "\n".join(parts)
