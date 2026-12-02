"""Scheduled jobs: "every morning at 09:00 clean my Downloads folder".

The schedule lives in the local database. A tiny background thread wakes up
every 20 seconds and fires whatever is due, handing the prompt to the agent.
Nothing runs in the cloud; if the PC is off at that minute, it simply does not
run that day (``catch_up`` makes it run once when the PC comes back).
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
GRACE_SECONDS = 90


def parse_time(value: str) -> tuple[int, int]:
    """'09:30' -> (9, 30). Raises ValueError on anything else."""
    text = (value or "").strip()
    if ":" not in text:
        raise ValueError("time ta HH:MM format e dao, e.g. 09:30")
    hh, mm = text.split(":", 1)
    hour, minute = int(hh), int(mm)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time ta 00:00 theke 23:59 er moddhe hobe")
    return hour, minute


def parse_days(value: str) -> str:
    """'daily' | 'mon,tue' | 'weekdays' | 'weekends' -> normalised string."""
    text = (value or "daily").strip().lower()
    if text in ("daily", "everyday", "every day", "*"):
        return "daily"
    if text == "weekdays":
        return "mon,tue,wed,thu,fri"
    if text == "weekends":
        return "sat,sun"
    parts = [p.strip()[:3] for p in text.replace(" ", "").split(",") if p.strip()]
    bad = [p for p in parts if p not in WEEKDAYS]
    if bad:
        raise ValueError(f"din bujhlam na: {bad}. mon,tue,wed,thu,fri,sat,sun ba daily")
    return ",".join(parts) or "daily"


def is_due(schedule: dict[str, Any], now: datetime, last_run: float | None) -> bool:
    """Should this schedule fire right now?"""
    if not schedule.get("enabled", 1):
        return False
    try:
        hour, minute = parse_time(str(schedule.get("time", "")))
    except (ValueError, TypeError):
        return False
    if (now.hour, now.minute) != (hour, minute):
        return False
    days = str(schedule.get("days") or "daily")
    if days != "daily":
        if now.strftime("%a").lower()[:3] not in days.split(","):
            return False
    if last_run:
        started = datetime.fromtimestamp(last_run)
        if started.strftime("%Y-%m-%d %H:%M") == now.strftime("%Y-%m-%d %H:%M"):
            return False  # already ran in this minute
        if (now - started).total_seconds() < GRACE_SECONDS:
            return False
    return True


class Scheduler:
    """Background loop that fires due schedules."""

    def __init__(
        self,
        memory: Any,
        on_fire: Callable[[dict[str, Any]], None],
        interval: float = 20.0,
    ) -> None:
        self.memory = memory
        self.on_fire = on_fire
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.fired: list[str] = []

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="sakha-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick(datetime.now())
            except Exception:  # noqa: BLE001 - a scheduler must never die
                pass
            self._stop.wait(self.interval)

    def tick(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """Check every schedule once. Returns the ones that fired."""
        moment = now or datetime.now()
        fired: list[dict[str, Any]] = []
        for schedule in self.memory.list_schedules():
            last_run = schedule.get("last_run") or None
            if not is_due(schedule, moment, last_run):
                continue
            self.memory.mark_schedule_run(int(schedule["id"]), time.time())
            fired.append(schedule)
            self.fired.append(f"{moment.strftime('%H:%M')} {schedule['title']}")
            try:
                self.on_fire(schedule)
            except Exception:  # noqa: BLE001
                pass
        return fired
