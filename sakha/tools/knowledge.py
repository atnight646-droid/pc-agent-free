"""Knowledge tools: index your own files, search them, and run a big job end to end."""
from __future__ import annotations

from typing import Any

from ..indexer import get_index
from ..planner import Planner
from ..runtime import ask as runtime_ask
from ..runtime import llm, memory
from .registry import B, I, OBJ, S, tool


@tool(
    "index_folder",
    "Read a folder (PDF, Word, Excel, PowerPoint, text, code) into the local index so "
    "you can answer questions from those documents later. Re-running only picks up new "
    "or changed files.",
    OBJ(
        {
            "folder": S("Folder to index, e.g. C:/Users/me/Documents"),
            "rebuild": B("throw the old index away first (default false)"),
            "max_files": I("Stop after this many files (default 500)"),
        },
        required=["folder"],
    ),
)
def index_folder(folder: str, rebuild: bool = False, max_files: int = 500) -> dict[str, Any]:
    return get_index().index_folder(folder, max_files=max(1, min(max_files, 5000)),
                                    rebuild=rebuild)


@tool(
    "index_file",
    "Add one file to the local document index (PDF, Word, Excel, PowerPoint, text, code).",
    OBJ({"path": S("File to index")}, required=["path"]),
)
def index_file(path: str) -> dict[str, Any]:
    from pathlib import Path as _Path

    file = _Path(path).expanduser()
    if not file.is_file():
        return {"error": f"file nei: {file}"}
    return get_index().add_file(file)


@tool(
    "search_docs",
    "Search the local document index. Returns the best matching chunks with their file "
    "paths, so answers can cite where they came from.",
    OBJ(
        {
            "query": S("Words to look for"),
            "limit": I("How many chunks (default 6)"),
        },
        required=["query"],
    ),
)
def search_docs(query: str, limit: int = 6) -> dict[str, Any]:
    hits = get_index().search(query, limit=max(1, min(limit, 20)))
    return {"query": query, "count": len(hits), "hits": hits}


@tool(
    "index_stats",
    "How many documents and chunks are in the local index.",
    OBJ({}),
)
def index_stats() -> dict[str, Any]:
    return get_index().stats()


@tool(
    "index_clear",
    "Delete the whole local document index (the files themselves are untouched).",
    OBJ({}),
    destructive=True,
)
def index_clear() -> dict[str, Any]:
    return {"removed_documents": get_index().clear()}


@tool(
    "deep_task",
    "For a big request with several parts: make a plan, work through it step by step, "
    "then check whether it actually finished. Use this instead of one huge instruction.",
    OBJ(
        {
            "request": S("The whole job, in plain words"),
            "max_steps": I("How many steps the plan may have (default 5)"),
        },
        required=["request"],
    ),
)
def deep_task(request: str, max_steps: int = 5) -> dict[str, Any]:
    planner = Planner(llm(), memory(), runtime_ask())
    result = planner.run(request, max_steps=max(2, min(max_steps, 8)))
    return {
        "task_id": result["task_id"],
        "plan": result["plan"],
        "steps": result["steps"],
        "verdict": result["verdict"],
        "results": result["results"],
    }
