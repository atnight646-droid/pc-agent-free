"""Learning tools: save a lesson, and write your own plugin."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .. import lessons
from ..config import app_dir
from ..runtime import cfg
from .registry import I, OBJ, S, tool


@tool(
    "lesson_save",
    "Write down something you learned about this PC or this user's way of working, so you "
    "do it better next time.",
    OBJ(
        {
            "text": S("The lesson, one or two lines"),
            "tags": S("Optional tags, e.g. 'files,pdf'"),
        },
        required=["text"],
    ),
)
def lesson_save(text: str, tags: str = "") -> dict[str, Any]:
    lesson_id = lessons.add(text, tags=tags, score=2)
    return {"saved": bool(lesson_id), "id": lesson_id}


@tool(
    "lesson_list",
    "Show the lessons you have collected (best first).",
    OBJ({"limit": I("How many (default 15)")}),
)
def lesson_list(limit: int = 15) -> dict[str, Any]:
    items = lessons.recent(max(1, min(limit, 50)))
    return {"count": len(items), "lessons": items}


@tool(
    "lesson_search",
    "Search your lessons for something you might already know.",
    OBJ({"query": S("Words to look for")}, required=["query"]),
)
def lesson_search(query: str) -> dict[str, Any]:
    items = lessons.search(query)
    return {"query": query, "count": len(items), "lessons": items}


@tool(
    "lesson_forget",
    "Delete a lesson that turned out to be wrong.",
    OBJ({"lesson_id": I("id from lesson_list")}, required=["lesson_id"]),
    destructive=True,
)
def lesson_forget(lesson_id: int) -> dict[str, Any]:
    return {"deleted": lessons.forget(int(lesson_id)), "id": lesson_id}


# ------------------------------------------------------------------ plugins
PLUGIN_TEMPLATE = '''"""Plugin written by Sakha."""
from sakha.tools.registry import S, OBJ, tool


@tool(
    "{name}",
    "{description}",
    OBJ({{"text": S("input")}}),
)
def {func}(text: str = "") -> dict:
    return {{"echo": text}}
'''


def _plugins_dir() -> Path:
    folder = Path(cfg().get("plugins_dir") or (Path.home() / "Sakha" / "plugins"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@tool(
    "plugin_write",
    "Write a new tool (a plugin) for yourself and load it straight away. The code must "
    "use the @tool decorator. DESTRUCTIVE: it runs code you wrote.",
    OBJ(
        {
            "name": S("File name without .py, e.g. my_tool"),
            "code": S("Full python source of the plugin"),
            "load": S("true = load it now (default true)"),
        },
        required=["name", "code"],
    ),
    destructive=True,
)
def plugin_write(name: str, code: str, load: str = "true") -> dict[str, Any]:
    clean = re.sub(r"[^a-zA-Z0-9_\-]", "_", (name or "plugin").strip())[:40] or "plugin"
    body = code or ""
    if "@tool" not in body:
        return {"error": "plugin e @tool decorator thakte hobe"}
    try:
        compile(body, f"{clean}.py", "exec")
    except SyntaxError as exc:
        return {"error": f"syntax error: {exc}"}

    folder = _plugins_dir()
    path = folder / f"{clean}.py"
    if path.exists():
        backup = path.with_suffix(".py.bak")
        try:
            backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError:
            pass
    path.write_text(body, encoding="utf-8")

    loaded: list[str] = []
    if str(load).strip().lower() not in ("false", "0", "no"):
        from ..plugins import load_plugins

        loaded = load_plugins(folder)

    return {
        "saved": str(path),
        "loaded": loaded,
        "note": "plugin ekhon theke tool hisebe available",
    }


@tool(
    "plugin_reload",
    "Reload every plugin from the plugins folder (picks up a file you edited by hand).",
    OBJ({}),
)
def plugin_reload() -> dict[str, Any]:
    from ..plugins import load_plugins
    from .registry import REGISTRY

    before = len(REGISTRY)
    loaded = load_plugins(_plugins_dir())
    return {
        "loaded": loaded,
        "tools_before": before,
        "tools_after": len(REGISTRY),
        "folder": str(_plugins_dir()),
    }


@tool(
    "plugin_template",
    "Give me a starter template for writing my own tool.",
    OBJ({"name": S("Tool name"), "description": S("What it does")}, required=["name"]),
)
def plugin_template(name: str, description: str = "does something useful") -> dict[str, Any]:
    func = re.sub(r"[^a-zA-Z0-9_]", "_", name or "my_tool")
    return {
        "template": PLUGIN_TEMPLATE.format(name=func, description=description, func=func),
        "note": "eta plugin_write e pathao",
    }
