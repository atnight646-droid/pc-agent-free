"""Local configuration for sakha.

Every secret stays on this computer, inside the user's own profile folder
(``%APPDATA%\\sakha\\config.json`` on Windows). Nothing is hardcoded and
nothing is sent anywhere except to the API you configured yourself.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_NAME = "sakha"

DEFAULTS: dict[str, Any] = {
    # --- API keys: the user fills these in, they are never shipped ---
    "llm_provider": "auto",  # auto | ollama | gemini
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "gemini_fast_model": "gemini-2.5-flash-lite",
    "fast_mode": True,
    "fast_max_chars": 400,
    "light_mode": False,
    "ollama_url": "http://localhost:11434",
    "ollama_model": "llama3.2:3b",
    # --- any OpenAI-compatible API (OpenAI, Groq, OpenRouter, DeepSeek, LM Studio...) ---
    "openai_base_url": "",
    "openai_api_key": "",
    "openai_model": "",
    "openai_label": "",
    # --- phone bridge (optional) ---
    "bridge_enabled": False,
    "telegram_token": "",
    "telegram_chat_id": "",
    "github_token": "",
    "github_owner": "",
    "google_drive_credentials": "",
    # --- behaviour ---
    "workspace_dir": "",
    "browser_profile_dir": "",
    "browser_channel": "chrome",
    "confirm_destructive": True,
    "allow_desktop_control": True,
    "desktop_confirm": False,
    "pdf_font": "",
    "tray": True,
    "max_tool_steps": 20,
    "bot_pos": "",
    # --- make it yours ---
    "bot_name": "Sakha",
    "hotkey": "ctrl+alt+space",
    "hotkey_enabled": True,
    "scheduler_enabled": True,
    "watcher_enabled": True,
    "check_updates": True,
    "persona": "",
    "plugins_dir": "",
    "theme": {},
}


def app_dir() -> Path:
    """Folder where config, memory db and the browser profile live."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return app_dir() / "config.json"


def load_config() -> dict[str, Any]:
    cfg: dict[str, Any] = dict(DEFAULTS)
    p = config_path()
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            pass
    if not cfg.get("workspace_dir"):
        cfg["workspace_dir"] = str(Path.home() / "Sakha")
    if not cfg.get("plugins_dir"):
        cfg["plugins_dir"] = str(Path.home() / "Sakha" / "plugins")
    if not isinstance(cfg.get("theme"), dict):
        cfg["theme"] = {}
    return cfg


def save_config(cfg: dict[str, Any]) -> Path:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def update_config(**kwargs: Any) -> dict[str, Any]:
    cfg = load_config()
    cfg.update({k: v for k, v in kwargs.items() if v is not None})
    save_config(cfg)
    return cfg
