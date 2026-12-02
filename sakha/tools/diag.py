"""Self check: one tool that says whether everything is healthy."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import app_dir
from ..runtime import cfg, memory
from .registry import OBJ, tool


@tool(
    "self_check",
    "Run a health check: engines, local index, tasks, schedules, watchers, disk, crash log. "
    "Use it when something feels broken, or before a big job.",
    OBJ({}),
)
def self_check() -> dict[str, Any]:
    settings = cfg()
    report: dict[str, Any] = {"version": _version()}

    # engines
    try:
        from ..llm import LLM

        status = LLM(settings).status()
        report["engines"] = {
            "order": status["active_order"],
            "gemini": status["gemini"]["detail"],
            "ollama": status["ollama"]["detail"],
            "any_api": status["openai"]["detail"],
        }
        report["engines_ready"] = any(
            status[key]["ready"] for key in ("gemini", "ollama", "openai")
        )
    except Exception as exc:  # noqa: BLE001
        report["engines"] = f"fail: {exc}"
        report["engines_ready"] = False

    # memory + index
    try:
        mem = memory()
        report["messages"] = mem.count_messages()
        report["notes"] = len(mem.list_notes())
        report["open_tasks"] = len(mem.list_tasks(status="open"))
        report["schedules"] = len(mem.list_schedules())
        report["watchers"] = len(mem.list_watches())
        report["recipes"] = len(mem.list_recipes())
        report["undoable"] = len(mem.list_journal(limit=20, only_undoable=True))
    except Exception as exc:  # noqa: BLE001
        report["memory"] = f"fail: {exc}"

    try:
        from ..indexer import get_index

        report["index"] = get_index().stats()
    except Exception as exc:  # noqa: BLE001
        report["index"] = f"fail: {exc}"

    # disk
    try:
        import shutil

        usage = shutil.disk_usage(str(app_dir()))
        report["disk_free_gb"] = round(usage.free / 1024 ** 3, 1)
    except OSError:
        pass

    # crash log
    log = app_dir() / "crash.log"
    report["crash_log"] = str(log) if log.exists() else ""
    report["app_dir"] = str(app_dir())
    report["tools"] = _tool_count()
    report["ok"] = bool(report.get("engines_ready"))
    return report


def _version() -> str:
    from .. import __version__

    return __version__


def _tool_count() -> int:
    from .registry import REGISTRY

    return len(REGISTRY)


@tool(
    "disk_report",
    "Quick disk report: free space on every drive (Windows) or the root.",
    OBJ({}),
)
def disk_report() -> dict[str, Any]:
    import shutil

    drives: list[str] = []
    if Path("C:/").exists():
        drives = [f"{letter}:/" for letter in "CDEFGH" if Path(f"{letter}:/").exists()]
    drives = drives or [str(Path.home().anchor or "/")]
    out = []
    for drive in drives:
        try:
            usage = shutil.disk_usage(drive)
            out.append({
                "drive": drive,
                "total_gb": round(usage.total / 1024 ** 3, 1),
                "free_gb": round(usage.free / 1024 ** 3, 1),
                "used_percent": round(usage.used / usage.total * 100, 1),
            })
        except OSError:
            continue
    return {"drives": out}
