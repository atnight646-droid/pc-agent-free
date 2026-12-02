"""Shared runtime holder: config, memory, LLM and a way to talk to the UI."""
from __future__ import annotations

from typing import Any, Callable


class Runtime:
    def __init__(
        self,
        cfg: dict[str, Any],
        memory: Any,
        notify: Callable[[str], None] | None = None,
        llm: Any = None,
    ) -> None:
        self.cfg = cfg
        self.memory = memory
        self.notify = notify or (lambda _msg: None)
        self.llm = llm
        self.ask: Callable[[str], str] | None = None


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


def set_llm(llm: Any) -> None:
    get_runtime().llm = llm


def llm() -> Any:
    """The shared LLM, used by tools that need vision (images, OCR, screen)."""
    rt = get_runtime()
    if rt.llm is None:
        raise RuntimeError("LLM set kora hoyni")
    return rt.llm


def set_ask(fn: Callable[[str], str]) -> None:
    """Let tools (the planner) run a full agent turn."""
    get_runtime().ask = fn


def ask(text: str) -> str:
    rt = get_runtime()
    if rt.ask is None:
        raise RuntimeError("ask set kora hoyni - agent chalu nei")
    return rt.ask(text)
