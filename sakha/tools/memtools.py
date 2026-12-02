"""Long term memory tools (backed by the local sqlite file)."""
from __future__ import annotations

from typing import Any

from ..runtime import memory
from .registry import I, OBJ, S, tool


@tool(
    "memory_save",
    "Remember a fact about the user or this PC for later sessions "
    "(e.g. key='downloads_folder', value='D:/Downloads').",
    OBJ({"key": S("Short key"), "value": S("Value to remember")}, required=["key", "value"]),
)
def memory_save(key: str, value: str) -> dict[str, Any]:
    memory().set_note(key.strip(), str(value))
    return {"saved": key.strip()}


@tool(
    "memory_get",
    "Read one remembered fact by key.",
    OBJ({"key": S("Key to read")}, required=["key"]),
)
def memory_get(key: str) -> dict[str, Any]:
    val = memory().get_note(key.strip())
    return {"key": key.strip(), "value": val, "found": val is not None}


@tool(
    "memory_list",
    "List every remembered fact.",
    OBJ({}),
)
def memory_list() -> dict[str, Any]:
    return {"notes": memory().list_notes()}


@tool(
    "memory_delete",
    "Forget one remembered fact.",
    OBJ({"key": S("Key to forget")}, required=["key"]),
)
def memory_delete(key: str) -> dict[str, Any]:
    return {"deleted": memory().delete_note(key.strip())}


@tool(
    "memory_recent_actions",
    "Show what this agent did recently (tool + arguments + result).",
    OBJ({"limit": I("How many (default 15)")}),
)
def memory_recent_actions(limit: int = 15) -> dict[str, Any]:
    return {"actions": memory().recent_actions(limit)}


@tool(
    "memory_clear_chat",
    "Wipe the stored chat history (notes and action log stay).",
    OBJ({}),
    destructive=True,
)
def memory_clear_chat() -> dict[str, Any]:
    return {"deleted_messages": memory().clear_messages()}


@tool(
    "usage_report",
    "How much work this session has done: model calls, tool calls, tokens and which "
    "engine answered.",
    OBJ({}),
)
def usage_report() -> dict[str, Any]:
    from .. import usage

    data = usage.snapshot()
    data["text"] = usage.report()
    return data
