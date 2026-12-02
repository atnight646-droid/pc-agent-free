"""Telegram bridge tools: send a message, check the bridge."""
from __future__ import annotations

from typing import Any

from ..bridge import TelegramBridge
from ..runtime import cfg
from .registry import OBJ, S, tool


def _bridge() -> TelegramBridge:
    settings = cfg()
    return TelegramBridge(
        settings.get("telegram_token") or "",
        settings.get("telegram_chat_id") or "",
    )


@tool(
    "telegram_send",
    "Send a message to your phone through the Telegram bot (needs a token in Settings).",
    OBJ({"text": S("Message to send")}, required=["text"]),
)
def telegram_send(text: str) -> dict[str, Any]:
    bridge = _bridge()
    ok = bridge.send(text)
    return {"sent": ok, "error": "" if ok else bridge.last_error}


@tool(
    "telegram_status",
    "Is the Telegram bridge configured, and what is its chat id?",
    OBJ({}),
)
def telegram_status() -> dict[str, Any]:
    settings = cfg()
    bridge = _bridge()
    ready, detail = bridge.available()
    return {
        "ready": ready,
        "detail": detail,
        "chat_id": bridge.chat_id,
        "enabled": bool(settings.get("bridge_enabled", False)),
        "handled": bridge.handled,
    }
