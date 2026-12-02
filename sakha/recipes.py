"""Recipes: record a job once, replay it with one word.

A recipe is just a list of tool calls taken from the action log, with
placeholders (``$path``, ``$file``...) that you can fill at replay time.

    recipe_save("clean downloads")        # from the last few tool calls
    recipe_run("clean downloads", {"path": "D:/Downloads"})
"""
from __future__ import annotations

from typing import Any

from .runtime import memory
from .tools.registry import REGISTRY

#: tools that are too risky to bake into a recipe without asking
RISKY = {
    "delete_files", "clean_recycle_bin", "uninstall_app", "winget_install",
    "winget_uninstall", "winget_upgrade_all", "drive_trash", "drive_empty_trash",
    "memory_clear_chat", "close_app", "desktop_action", "schedule_remove",
    "watch_remove", "recipe_delete",
}

PLACEHOLDER_HINT = "args e '$path' / '$file' er moto placeholder rakho, replay e bharbe"


def _substitute(value: Any, overrides: dict[str, Any]) -> Any:
    if isinstance(value, str) and value.startswith("$") and len(value) > 1:
        return overrides.get(value[1:], value)
    if isinstance(value, dict):
        return {k: _substitute(v, overrides) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, overrides) for v in value]
    return value


def save_from_log(name: str, count: int = 8, allow_risky: bool = False) -> dict[str, Any]:
    """Turn the last few tool calls into a named recipe."""
    import json

    actions = memory().recent_actions(limit=max(1, min(count, 25)))
    steps: list[dict[str, Any]] = []
    skipped: list[str] = []
    for action in reversed(actions):
        tool = action["tool"]
        if tool not in REGISTRY:
            skipped.append(tool)
            continue
        if not allow_risky and (tool in RISKY or REGISTRY[tool].destructive):
            skipped.append(tool)
            continue
        try:
            args = json.loads(action["args"]) if action["args"] else {}
        except (json.JSONDecodeError, TypeError):
            args = {}
        steps.append({"tool": tool, "args": args})

    if not steps:
        return {"error": "recipe banano jay ni - kono repeatable tool call nei", "skipped": skipped}

    recipe_id = memory().save_recipe(name, steps)
    return {
        "id": recipe_id,
        "name": name,
        "steps": len(steps),
        "tools": [s["tool"] for s in steps],
        "skipped": skipped,
        "hint": PLACEHOLDER_HINT,
    }


def run(name: str, overrides: dict[str, Any] | None = None,
        allow_risky: bool = False) -> dict[str, Any]:
    """Replay a recipe. Risky steps are skipped unless allow_risky is set."""
    recipe = memory().get_recipe(name)
    if not recipe:
        return {"error": f"recipe nei: {name}"}

    overrides = overrides or {}
    results: list[dict[str, Any]] = []
    for index, step in enumerate(recipe["steps"], start=1):
        tool = step.get("tool", "")
        entry = REGISTRY.get(tool)
        if entry is None:
            results.append({"step": index, "tool": tool, "ok": False, "error": "tool nei"})
            continue
        if not allow_risky and (tool in RISKY or entry.destructive):
            results.append({"step": index, "tool": tool, "ok": False, "skipped": "risky"})
            continue
        args = _substitute(step.get("args") or {}, overrides)
        try:
            out = entry.func(**args)
            ok = not (isinstance(out, dict) and ("error" in out or "declined" in out))
            results.append({"step": index, "tool": tool, "ok": ok, "result": str(out)[:300]})
        except Exception as exc:  # noqa: BLE001
            results.append({"step": index, "tool": tool, "ok": False, "error": str(exc)})

    memory().bump_recipe(name)
    done = sum(1 for r in results if r.get("ok"))
    return {
        "recipe": recipe["name"],
        "steps": len(results),
        "ok": done,
        "failed": len(results) - done,
        "results": results,
    }
