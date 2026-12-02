"""Scheduled jobs and the update checker, as tools the agent can call."""
from __future__ import annotations

from typing import Any

from ..runtime import memory
from ..scheduler import parse_days, parse_time
from ..updater import check as check_update_now
from .registry import B, I, OBJ, S, tool


@tool(
    "schedule_add",
    "Run something automatically at a fixed time. Example: every morning at 09:00 "
    "clean the Downloads folder. The PC has to be on at that minute.",
    OBJ(
        {
            "title": S("Short name, e.g. 'morning cleanup'"),
            "prompt": S("What to ask Sakha at that time, in plain words"),
            "time": S("24-hour time, e.g. 09:00"),
            "days": S("daily | weekdays | weekends | mon,tue,wed"),
        },
        required=["title", "prompt", "time"],
    ),
)
def schedule_add(title: str, prompt: str, time: str, days: str = "daily") -> dict[str, Any]:
    try:
        hour, minute = parse_time(time)
        normalised_days = parse_days(days)
    except ValueError as exc:
        return {"error": str(exc)}
    schedule_id = memory().add_schedule(title, prompt, f"{hour:02d}:{minute:02d}", normalised_days)
    return {
        "id": schedule_id,
        "title": title,
        "at": f"{hour:02d}:{minute:02d}",
        "days": normalised_days,
        "note": "PC chalu thakle ei somoy kaj ta chalbe",
    }


@tool(
    "schedule_list",
    "List the scheduled jobs.",
    OBJ({}),
)
def schedule_list() -> dict[str, Any]:
    jobs = memory().list_schedules()
    return {"count": len(jobs), "schedules": jobs}


@tool(
    "schedule_remove",
    "Delete a scheduled job by its id.",
    OBJ({"schedule_id": I("The id from schedule_list")}, required=["schedule_id"]),
)
def schedule_remove(schedule_id: int) -> dict[str, Any]:
    return {"removed": memory().remove_schedule(int(schedule_id)), "id": schedule_id}


@tool(
    "schedule_toggle",
    "Pause or resume a scheduled job.",
    OBJ(
        {
            "schedule_id": I("The id from schedule_list"),
            "enabled": B("true = resume, false = pause"),
        },
        required=["schedule_id", "enabled"],
    ),
)
def schedule_toggle(schedule_id: int, enabled: bool) -> dict[str, Any]:
    ok = memory().set_schedule_enabled(int(schedule_id), bool(enabled))
    return {"updated": ok, "id": schedule_id, "enabled": bool(enabled)}


@tool(
    "check_update",
    "Check GitHub for a newer version of Sakha.",
    OBJ({}),
)
def check_update() -> dict[str, Any]:
    return check_update_now()
