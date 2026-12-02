"""Cheap usage counters: how much the assistant has actually been doing.

Kept in memory (no disk writes on the hot path) and flushed to the memory
database when the app closes, so ``sakha --check`` can show the totals.
"""
from __future__ import annotations

import threading
from typing import Any

_lock = threading.Lock()
_counts: dict[str, int] = {
    "llm_calls": 0,
    "tool_calls": 0,
    "prompt_chars": 0,
    "reply_chars": 0,
    "errors": 0,
    "retries": 0,
}
_providers: dict[str, int] = {}


def bump_provider(name: str) -> None:
    """Count how many answers each engine produced."""
    if not name:
        return
    with _lock:
        _providers[name] = _providers.get(name, 0) + 1


def providers() -> dict[str, int]:
    with _lock:
        return dict(_providers)


def bump(kind: str, amount: int = 1) -> None:
    with _lock:
        _counts[kind] = _counts.get(kind, 0) + int(amount)


def snapshot() -> dict[str, Any]:
    with _lock:
        data = dict(_counts)
    # rough token estimate: ~4 characters per token
    data["tokens_estimate"] = (data["prompt_chars"] + data["reply_chars"]) // 4
    data["by_engine"] = providers()
    return data


def report() -> str:
    """A short human readable line for the CLI and the chat."""
    data = snapshot()
    engines = ", ".join(f"{name} {count}" for name, count in data["by_engine"].items()) or "none yet"
    return (
        f"{data['llm_calls']} model calls, {data['tool_calls']} tool calls, "
        f"~{data['tokens_estimate']} tokens, {data['errors']} errors. Engines: {engines}"
    )


def reset() -> None:
    with _lock:
        for key in _counts:
            _counts[key] = 0
        _providers.clear()


def flush_to(memory: Any) -> None:
    """Store the totals in the local database (best effort)."""
    try:
        for key, value in snapshot().items():
            memory.set_note(f"usage_{key}", str(value))
    except Exception:  # noqa: BLE001
        pass
