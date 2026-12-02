"""Telegram bridge: talk to Sakha from your phone.

Optional and off by default. Give it a bot token and (once) your chat id, and a
background thread polls Telegram, hands each message to the agent, and sends the
answer back. Nothing else leaves the machine.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

import requests

API = "https://api.telegram.org/bot{token}/{method}"
MAX_REPLY = 3800  # Telegram's limit is 4096


def parse_update(update: dict[str, Any]) -> tuple[int, str] | None:
    """(chat_id, text) from one Telegram update, or None if it is not a message."""
    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat") or {}
    text = message.get("text") or ""
    chat_id = chat.get("id")
    if chat_id is None or not text.strip():
        return None
    return int(chat_id), text.strip()


class TelegramBridge:
    """Long-poll ``getUpdates`` and answer through the agent."""

    def __init__(
        self,
        token: str,
        chat_id: int | str | None = None,
        on_message: Callable[[str], str] | None = None,
        interval: float = 3.0,
        timeout: int = 25,
    ) -> None:
        self.token = (token or "").strip()
        self.chat_id = int(chat_id) if str(chat_id or "").strip().lstrip("-").isdigit() else None
        self.on_message = on_message or (lambda text: "")
        self.interval = interval
        self.timeout = timeout
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._offset = 0
        self.handled = 0
        self.last_error = ""

    # ------------------------------------------------------------------
    def _url(self, method: str) -> str:
        return API.format(token=self.token, method=method)

    def send(self, text: str, chat_id: int | None = None) -> bool:
        target = chat_id or self.chat_id
        if not self.token or not target:
            self.last_error = "token ba chat_id nei"
            return False
        try:
            resp = requests.post(
                self._url("sendMessage"),
                json={"chat_id": target, "text": (text or "")[:MAX_REPLY],
                      "disable_web_page_preview": True},
                timeout=20,
            )
            if resp.status_code != 200:
                self.last_error = f"{resp.status_code} {resp.text[:200]}"
                return False
            return True
        except requests.RequestException as exc:
            self.last_error = f"network: {exc}"
            return False

    def available(self) -> tuple[bool, str]:
        if not self.token:
            return False, "telegram token nei (Settings > Telegram)"
        return True, f"telegram bot ok, chat {self.chat_id or 'any'}"

    def poll_once(self) -> list[tuple[int, str]]:
        """Fetch and answer pending messages once. Returns (chat_id, text) pairs."""
        if not self.token:
            return []
        try:
            resp = requests.get(
                self._url("getUpdates"),
                params={"offset": self._offset, "timeout": 0},
                timeout=20,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            self.last_error = f"poll: {exc}"
            return []

        if not data.get("ok"):
            self.last_error = str(data.get("description", "telegram error"))[:200]
            return []

        seen: list[tuple[int, str]] = []
        for update in data.get("result", []):
            self._offset = max(self._offset, int(update.get("update_id", 0)) + 1)
            parsed = parse_update(update)
            if not parsed:
                continue
            chat_id, text = parsed
            if self.chat_id and chat_id != self.chat_id:
                continue  # ignore strangers
            self.handled += 1
            seen.append((chat_id, text))
            try:
                reply = self.on_message(text)
            except Exception as exc:  # noqa: BLE001
                reply = f"[error] {exc}"
            self.send(reply or "(kono uttor nei)", chat_id=chat_id)
        return seen

    # ------------------------------------------------------------------
    def start(self) -> bool:
        ok, why = self.available()
        if not ok:
            self.last_error = why
            return False
        self._thread = threading.Thread(target=self._loop, name="sakha-telegram", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception:  # noqa: BLE001
                pass
            self._stop.wait(self.interval)
