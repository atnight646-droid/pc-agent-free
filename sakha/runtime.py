"""Shared runtime holder: config, memory, and a way to talk to the UI."""
from __future__ import annotations

from typing import Any, Callable


class Runtime:
    def __init__(
        self,
        cfg: dict[str, Any],
        memory: Any,
        notify: Callable[[str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.memory = memory
        self.notify = notify or (lambda _msg: None)


_runtime: Runtime | None = None


def set_runtime(rt: Runtime) -> None:
    global _runtime
    _runtime = rt


def get_runtime() -> Runtime:
    if _runtime is None:
        raise RuntimeError("runtime is not initialised yet")
    return _runtime


def cfg() -> dict[str, Any]:
    return get_runtime().cfg


def memory() -> Any:
    return get_runtime().memory


def notify(msg: str) -> None:
    """Push a message to the on-screen bot (used by reminders)."""
    try:
        get_runtime().notify(msg)
    except Exception:  # noqa: BLE001 - never break a tool because of the UI
        pass


def set_notifier(fn: Callable[[str], None]) -> None:
    get_runtime().notify = fn
