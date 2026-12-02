"""A small task list, so a long job survives a restart and never gets lost."""
from __future__ import annotations

from typing import Any

from ..runtime import memory
from .registry import ARR, I, OBJ, S, tool

STATUSES = ["open", "doing", "done", "blocked"]


@tool(
    "task_add",
    "Start a big job: save it with its steps so nothing is forgotten, even after a "
    "restart. Use this first when the user asks for something with several steps.",
    OBJ(
        {
            "title": S("Short title, e.g. 'Install MySQL Workbench and export a table to PDF'"),
            "steps": ARR("The steps, in order"),
        },
        required=["title"],
    ),
)
def task_add(title: str, steps: list[str] | None = None) -> dict[str, Any]:
    task_id = memory().add_task(title.strip(), [str(s) for s in (steps or [])])
    return {"task_id": task_id, "title": title, "steps": steps or [], "status": "open"}


@tool(
    "task_list",
    "List the tasks (open ones by default) with their steps and status.",
    OBJ({"status": S("open | doing | done | blocked | all (default open)")}),
)
def task_list(status: str = "open") -> dict[str, Any]:
    wanted = "" if status.strip().lower() in ("", "all") else status.strip().lower()
    tasks = memory().list_tasks(status=wanted)
    return {"count": len(tasks), "tasks": tasks}


@tool(
    "task_update",
    "Mark a task as doing / done / blocked, or add a note.",
    OBJ(
        {
            "task_id": I("The id from task_add"),
            "status": S("open | doing | done | blocked", STATUSES),
            "note": S("Optional note about where it got to"),
        },
        required=["task_id"],
    ),
)
def task_update(task_id: int, status: str = "", note: str = "") -> dict[str, Any]:
    ok = memory().update_task(int(task_id), status=status, note=note)
    return {"updated": ok, "task_id": task_id, "status": status or "unchanged"}


@tool(
    "memory_search",
    "Search the whole conversation history for a word or phrase - long term recall "
    "('amar sei file ta kothay chilo?').",
    OBJ(
        {
            "query": S("Word or phrase to look for"),
            "limit": I("How many hits (default 10)"),
        },
        required=["query"],
    ),
)
def memory_search(query: str, limit: int = 10) -> dict[str, Any]:
    hits = memory().search_messages(query, limit=max(1, min(limit, 50)))
    return {"query": query, "hits": hits, "count": len(hits)}


@tool(
    "memory_summary",
    "Show the rolling summary of the older conversation (the long term memory).",
    OBJ({}),
)
def memory_summary() -> dict[str, Any]:
    summary = memory().latest_summary()
    if not summary:
        return {"summary": "", "note": "ekhono summary nei"}
    return {"summary": summary["text"], "up_to_message": summary["up_to_id"]}
