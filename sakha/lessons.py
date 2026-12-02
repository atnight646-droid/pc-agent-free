"""Lessons: the assistant writing down what worked and what did not.

A lesson is one short line of experience, kept in the local database and injected
into the system prompt (the highest scoring ones). Failed tools are recorded
automatically, so the same mistake is less likely to repeat - this is the
"learn from your own work" loop, without any training.
"""
from __future__ import annotations

from typing import Any

from .runtime import memory

PROMPT_LIMIT = 6


def add(text: str, tags: str = "", score: int = 1) -> int:
    clean = " ".join(str(text or "").split())[:400]
    if len(clean) < 8:
        return 0
    try:
        return memory().add_lesson(clean, tags, score)
    except Exception:  # noqa: BLE001 - learning must never break a task
        return 0


def record_failure(tool: str, error: str) -> int:
    """Called automatically when a tool returns an error."""
    text = f"{tool} fail korechilo: {str(error)[:220]}. Porer bar onno bhabe chesta koro."
    return add(text, tags=f"failure,{tool}", score=1)


def record_success(tool: str, note: str = "") -> int:
    detail = f" - {note}" if note else ""
    return add(f"{tool} ei kaj e bhalo korechilo{detail}", tags=f"success,{tool}", score=2)


def search(query: str, limit: int = 8) -> list[dict[str, Any]]:
    try:
        return memory().search_lessons(query, limit)
    except Exception:  # noqa: BLE001
        return []


def recent(limit: int = 20) -> list[dict[str, Any]]:
    try:
        return memory().list_lessons(limit)
    except Exception:  # noqa: BLE001
        return []


def forget(lesson_id: int) -> bool:
    try:
        return memory().delete_lesson(lesson_id)
    except Exception:  # noqa: BLE001
        return False


def reinforce(lesson_id: int, delta: int = 1) -> bool:
    try:
        return memory().bump_lesson(lesson_id, delta)
    except Exception:  # noqa: BLE001
        return False


def prompt_block(limit: int = PROMPT_LIMIT) -> str:
    """The lines that go into the system prompt."""
    items = recent(limit)
    if not items:
        return ""
    lines = [f"- {item['text']}" for item in items]
    return "Lessons from earlier work (respect these):\n" + "\n".join(lines)
