"""Example plugin: copy this file into your plugins folder and restart.

Plugins folder (default): C:\\Users\\<you>\\PC-Agent\\plugins
Change it with the ``plugins_dir`` config key or in Settings.

Every function decorated with ``@tool`` becomes something the agent can call.
Nothing else in the project needs to change.
"""
from __future__ import annotations

import platform
import shutil
from datetime import datetime

from pc_agent.tools.registry import I, OBJ, S, tool


@tool(
    "say_hello",
    "Greet a person by name. Example of the smallest possible tool.",
    OBJ({"name": S("Who to greet")}, required=["name"]),
)
def say_hello(name: str) -> dict:
    return {"message": f"Hello {name}!"}


@tool(
    "system_info",
    "Show basic information about this PC (OS, machine, disk free space).",
    OBJ({}),
)
def system_info() -> dict:
    total, used, free = shutil.disk_usage("/")
    gb = lambda n: round(n / 1024 ** 3, 1)  # noqa: E731
    return {
        "os": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "disk_total_gb": gb(total),
        "disk_free_gb": gb(free),
        "now": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


@tool(
    "countdown",
    "Days left until a date (YYYY-MM-DD). Example of a tool with arguments.",
    OBJ({"date": S("Target date, format YYYY-MM-DD")}, required=["date"]),
)
def countdown(date: str) -> dict:
    target = datetime.strptime(date, "%Y-%m-%d").date()
    days = (target - datetime.now().date()).days
    return {"date": date, "days_left": days, "past": days < 0}


@tool(
    "make_backup_name",
    "Build a timestamped backup file name for a file, e.g. report.pdf -> report-2026-12-01.pdf",
    OBJ({"filename": S("Original file name")}, required=["filename"]),
)
def make_backup_name(filename: str) -> dict:
    stamp = datetime.now().strftime("%Y-%m-%d")
    if "." in filename:
        stem, _, ext = filename.rpartition(".")
        return {"backup_name": f"{stem}-{stamp}.{ext}"}
    return {"backup_name": f"{filename}-{stamp}"}
