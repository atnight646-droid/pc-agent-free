"""Tiny translation layer for the window text (English + Bengali).

The agent's replies are translated by the model; this only covers the buttons
and labels of the app itself. Add a language by adding one dict to ``STRINGS``.
"""
from __future__ import annotations

from typing import Callable

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": "Hi! I am {name}. I can tidy your folders, clean junk, remove apps, "
                   "drive Chrome and YouTube, write code and publish it to GitHub. What should I do?",
        "open_chat": "Open chat",
        "send": "Send",
        "stop": "Stop",
        "settings": "Settings",
        "activity": "Activity",
        "help": "Examples",
        "hide": "Hide",
        "ready": "ready",
        "thinking": "thinking...",
        "stopping": "stopping...",
        "stopped": "Stopped.",
        "you": "You",
        "examples_title": "Tap one to try it:",
        "chat_cleared": "Chat history cleared.",
        # settings
        "tab_keys": "Keys",
        "tab_behaviour": "Behaviour",
        "tab_look": "Look",
        "tab_advanced": "Advanced",
        "f_provider": "Model engine (auto / ollama / gemini)",
        "f_ollama_url": "Ollama address (local engine)",
        "f_ollama_model": "Ollama model (runs offline, no key)",
        "f_allow_desktop": "Allow mouse + keyboard control",
        "f_desktop_confirm": "Ask before every click (slower, safer)",
        "f_screen": "Screen",
        "screen_attached": "Screenshot attached - now type your question",
        "screen_fail": "Screenshot fail: {error}",
        "provider_note": "auto = local Ollama if it is running, else Gemini.",
        "f_provider": "Model engine (auto / ollama / gemini)",
        "f_ollama_url": "Ollama er address (local engine)",
        "f_ollama_model": "Ollama model (offline chole, key lage na)",
        "f_allow_desktop": "Mouse + keyboard control chalu",
        "f_desktop_confirm": "Protita click er age jiggesh korbe (dhire, nirapod)",
        "f_screen": "Screen",
        "screen_attached": "Screenshot attach hoyeche - ekhon prosno likho",
        "screen_fail": "Screenshot fail: {error}",
        "provider_note": "auto = Ollama cholle seta, na hole Gemini.",
        "f_any_api": "Any API (OpenAI, Groq, OpenRouter, DeepSeek, LM Studio...)",
        "f_api_base": "API base URL (e.g. https://api.groq.com/openai/v1)",
        "f_api_key": "API key for that service",
        "f_api_model": "Model name (e.g. llama-3.3-70b-versatile)",
        "f_any_api": "J kono API (OpenAI, Groq, OpenRouter, DeepSeek, LM Studio...)",
        "f_api_base": "API base URL (jemon https://api.groq.com/openai/v1)",
        "f_api_key": "Sei service er API key",
        "f_api_model": "Model er naam (jemon llama-3.3-70b-versatile)",
        "f_gemini_key": "Gemini API key (free: aistudio.google.com/apikey)",
        "f_model": "Gemini model",
        "f_github": "GitHub token (scope: repo)",
        "f_github_owner": "GitHub username (optional)",
        "f_drive": "Drive credentials.json path (optional)",
        "f_persona": "Persona / extra instructions (the bot follows this)",
        "f_confirm": "Ask before destructive actions",
        "f_steps": "Max tool steps per question",
        "f_lang": "Window language",
        "f_tray": "Show tray icon",
        "f_name": "Bot name",
        "f_accent": "Accent colour",
        "f_emoji": "Emoji inside the bot (optional)",
        "f_workspace": "Workspace folder for generated code",
        "f_plugins": "Plugins folder (your own tools)",
        "f_profile": "Chrome profile folder",
        "f_channel": "Browser channel (chrome / empty = bundled)",
        "save": "Save",
        "test_key": "Test key",
        "cancel": "Cancel",
        "saved": "Saved. Restart to see name / colour changes.",
        "key_ok": "Key works. Reply: {reply}",
        "key_fail": "Key test failed:\n{error}",
        "open_config": "Open config folder",
        "open_plugins": "Open plugins folder",
        "clear_chat": "Clear chat history",
        "preset": "Colour presets",
        "key_note": "Keys stay on this PC only.",
        # wizard
        "wiz_title": "Welcome to {name}",
        "wiz_body": "Two things and you are done:\n\n"
                    "1. Paste your free Gemini API key (aistudio.google.com/apikey)\n"
                    "   - or skip and use a local Ollama model (Settings > Keys)\n"
                    "2. Press Test & save\n\n"
                    "Everything else - GitHub, Google Drive, plugins - can wait.",
        "wiz_go": "Test & save",
        "wiz_skip": "Later",
        # activity
        "act_title": "What the bot did",
        "act_empty": "Nothing yet.",
        # confirm
        "confirm_title": "{name} - confirm",
        "confirm_note": "This action cannot be undone easily.",
    },
    "bn": {
        "welcome": "Namaskar! Ami {name}. Folder organise, junk clean, app remove, "
                   "Chrome + YouTube chalano, code likhe GitHub e dewa - shob korte pari. Ki kori?",
        "open_chat": "Chat kholo",
        "send": "Pathao",
        "stop": "Thamo",
        "settings": "Settings",
        "activity": "Ki korlam",
        "help": "Example",
        "hide": "Lukao",
        "ready": "ready",
        "thinking": "bhabchi...",
        "stopping": "thamtchi...",
        "stopped": "Thamiye diyechi.",
        "you": "Tumi",
        "examples_title": "Ekta chepe dekho:",
        "chat_cleared": "Chat history muchhe geche.",
        "tab_keys": "Key",
        "tab_behaviour": "Svabhav",
        "tab_look": "Dekhte",
        "tab_advanced": "Advanced",
        "f_gemini_key": "Gemini API key (free: aistudio.google.com/apikey)",
        "f_model": "Gemini model",
        "f_github": "GitHub token (scope: repo)",
        "f_github_owner": "GitHub username (optional)",
        "f_drive": "Drive credentials.json er path (optional)",
        "f_persona": "Persona / extra nirdesh (bot eta manbe)",
        "f_confirm": "Bipojjonok kajer age jiggesh korbe",
        "f_steps": "Ek prosner jonno max tool step",
        "f_lang": "Window er bhasha",
        "f_tray": "Tray icon dekhabe",
        "f_name": "Bot er naam",
        "f_accent": "Mukhya rong",
        "f_emoji": "Bot er vitore emoji (optional)",
        "f_workspace": "Code joma hobe je folder e",
        "f_plugins": "Plugins folder (nijer tool)",
        "f_profile": "Chrome profile folder",
        "f_channel": "Browser channel (chrome / khali = bundled)",
        "save": "Save",
        "test_key": "Key test",
        "cancel": "Bondho",
        "saved": "Save hoye geche. Naam / rong change dekhte app restart koro.",
        "key_ok": "Key kaj korche. Reply: {reply}",
        "key_fail": "Key test fail:\n{error}",
        "open_config": "Config folder kholo",
        "open_plugins": "Plugins folder kholo",
        "clear_chat": "Chat history muchao",
        "preset": "Rong er preset",
        "key_note": "Key shudhu ei PC te thake.",
        "wiz_title": "{name} e swagatam",
        "wiz_body": "Dui ta kaj, tarpor sesh:\n\n"
                    "1. Tomar free Gemini API key paste koro (aistudio.google.com/apikey)\n"
                    "   - ba Ollama local model use koro (Settings > Keys)\n"
                    "2. 'Test & save' chepo\n\n"
                    "Baki - GitHub, Google Drive, plugins - pore korte parbe.",
        "wiz_go": "Test & save",
        "wiz_skip": "Pore",
        "act_title": "Bot ki ki korlo",
        "act_empty": "Ekhono kichu na.",
        "confirm_title": "{name} - nishchit?",
        "confirm_note": "Ei kaj ta sahaje undo hobe na.",
    },
}

#: ready-made example prompts shown in the chat window
EXAMPLES: dict[str, list[str]] = {
    "en": [
        "Organise my Downloads folder, show a preview first",
        "Find duplicate files in C:/Users/me/Pictures",
        "Delete old .tmp and .log files, list them first",
        "Search YouTube for python asyncio tutorial, top 5",
        "Write a python script that renames all images, then publish it to GitHub",
        "Which apps on this PC can I uninstall?",
        "How much disk space is left?",
        "Remind me in 30 minutes to take a break",
    ],
    "bn": [
        "Amar Downloads folder organise koro, age preview dekhao",
        "C:/Users/me/Pictures e duplicate file khujo",
        "Purono .tmp .log file delete koro, age list dekhao",
        "YouTube e python asyncio tutorial khujo, top 5 dao",
        "Ekta python script likho ja sob image rename kore, tarpor GitHub e publish koro",
        "Ei PC te kono app uninstall korte pari?",
        "Koto disk space baki ache?",
        "30 minute pore break nite mone koriye de",
    ],
}

THEME_PRESETS: dict[str, dict[str, str]] = {
    "Midnight": {"accent": "#1d4ed8", "accent_light": "#60a5fa", "bg": "#0b1220", "panel": "#111a2e",
                 "input": "#1e293b", "text": "#e2e8f0", "muted": "#64748b", "bot_bg": "#0f172a"},
    "Violet": {"accent": "#7c3aed", "accent_light": "#c4b5fd", "bg": "#12081f", "panel": "#1d1030",
               "input": "#2a1745", "text": "#f5f3ff", "muted": "#8b7aa8", "bot_bg": "#12081f"},
    "Forest": {"accent": "#15803d", "accent_light": "#86efac", "bg": "#0a1410", "panel": "#102019",
               "input": "#1b3327", "text": "#e7f5ec", "muted": "#6b8f7c", "bot_bg": "#0a1410"},
    "Sunset": {"accent": "#c2410c", "accent_light": "#fdba74", "bg": "#160d08", "panel": "#241309",
               "input": "#38200f", "text": "#fdf1e7", "muted": "#9c7a63", "bot_bg": "#160d08"},
}


def make_t(lang: str) -> Callable[..., str]:
    """Return a ``t(key, **kwargs)`` function for *lang* (falls back to English)."""
    table = STRINGS.get(lang) or STRINGS["en"]
    fallback = STRINGS["en"]

    def t(key: str, **kwargs: object) -> str:
        text = table.get(key) or fallback.get(key) or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError):
                return text
        return text

    return t


def examples(lang: str) -> list[str]:
    return EXAMPLES.get(lang) or EXAMPLES["en"]
