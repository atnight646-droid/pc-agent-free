"""Undo, folder watchers and recipes, as tools the agent can call."""
from __future__ import annotations

from typing import Any

from .. import journal, recipes
from ..runtime import memory
from .registry import B, I, OBJ, S, ARR, tool

RISKY = recipes.RISKY


@tool(
    "undo_last",
    "Undo the last file change (organise, delete, zip...). It moves files back to where "
    "they were, or restores them from the Recycle Bin on Windows.",
    OBJ({"journal_id": I("Which journal entry (0 = the last one)")}),
    destructive=True,
)
def undo_last(journal_id: int = 0) -> dict[str, Any]:
    return journal.undo(journal_id or None)


@tool(
    "journal_list",
    "Show what the assistant changed recently, and whether it can be undone.",
    OBJ({"limit": I("How many entries (default 10)")}),
)
def journal_list(limit: int = 10) -> dict[str, Any]:
    entries = memory().list_journal(limit=max(1, min(limit, 50)))
    return {
        "count": len(entries),
        "entries": [
            {
                "id": e["id"],
                "tool": e["tool"],
                "summary": e["summary"],
                "changes": len(e["ops"]),
                "undoable": e["undoable"] and not e["undone"],
                "at": e["at"],
            }
            for e in entries
        ],
    }


# ------------------------------------------------------------------ watches
@tool(
    "watch_add",
    "Watch a folder: when a new file matches the pattern, do something. "
    "action is either a plain instruction for the agent or 'sort' to file it away.",
    OBJ(
        {
            "folder": S("Folder to watch, e.g. C:/Users/me/Downloads"),
            "pattern": S("File name pattern, e.g. *.pdf or *.jpg,*.png (default *)"),
            "action": S("What to do with the new file, e.g. 'ei file ta organise koro' or 'sort'"),
        },
        required=["folder", "action"],
    ),
)
def watch_add(folder: str, action: str, pattern: str = "*") -> dict[str, Any]:
    from pathlib import Path

    root = Path(folder).expanduser()
    if not root.is_dir():
        return {"error": f"folder nei: {root}"}
    watch_id = memory().add_watch(str(root), pattern or "*", action)
    return {
        "id": watch_id,
        "folder": str(root),
        "pattern": pattern or "*",
        "action": action,
        "note": "prothom scan ta ekhonkar file gulo mone rakhbe, tarpor notun file e kaj korbe",
    }


@tool(
    "watch_list",
    "List the folder watchers.",
    OBJ({}),
)
def watch_list() -> dict[str, Any]:
    rules = memory().list_watches()
    return {"count": len(rules), "watches": rules}


@tool(
    "watch_toggle",
    "Pause or resume a folder watcher.",
    OBJ({"watch_id": I("id from watch_list"), "enabled": B("true = resume, false = pause")},
        required=["watch_id", "enabled"]),
)
def watch_toggle(watch_id: int, enabled: bool) -> dict[str, Any]:
    return {"updated": memory().set_watch_enabled(int(watch_id), bool(enabled)), "id": watch_id}


@tool(
    "watch_remove",
    "Delete a folder watcher.",
    OBJ({"watch_id": I("id from watch_list")}, required=["watch_id"]),
    destructive=True,
)
def watch_remove(watch_id: int) -> dict[str, Any]:
    return {"removed": memory().remove_watch(int(watch_id)), "id": watch_id}


# ------------------------------------------------------------------ recipes
@tool(
    "recipe_save",
    "Save the last few tool calls as a named recipe you can replay later "
    "('ei kaj ta mone rakho').",
    OBJ(
        {
            "name": S("Recipe name, e.g. 'weekly cleanup'"),
            "count": I("How many of the last tool calls to record (default 8)"),
            "allow_risky": B("include delete/uninstall steps too (default false)"),
        },
        required=["name"],
    ),
)
def recipe_save(name: str, count: int = 8, allow_risky: bool = False) -> dict[str, Any]:
    return recipes.save_from_log(name, count=count, allow_risky=allow_risky)


@tool(
    "recipe_run",
    "Replay a saved recipe. Pass overrides to fill placeholders, e.g. "
    "{'path': 'D:/Downloads'}.",
    OBJ(
        {
            "name": S("Recipe name"),
            "overrides": OBJ({}, desc="placeholder name -> value, e.g. {'path': 'D:/x'}"),
            "allow_risky": B("also run delete/uninstall steps (default false)"),
        },
        required=["name"],
    ),
    destructive=True,
)
def recipe_run(name: str, overrides: dict[str, Any] | None = None,
               allow_risky: bool = False) -> dict[str, Any]:
    return recipes.run(name, overrides=overrides or {}, allow_risky=allow_risky)


@tool(
    "recipe_list",
    "List the saved recipes.",
    OBJ({}),
)
def recipe_list() -> dict[str, Any]:
    items = memory().list_recipes()
    return {"count": len(items), "recipes": items}


@tool(
    "recipe_delete",
    "Delete a saved recipe.",
    OBJ({"name": S("Recipe name")}, required=["name"]),
    destructive=True,
)
def recipe_delete(name: str) -> dict[str, Any]:
    return {"deleted": memory().delete_recipe(name), "name": name}
