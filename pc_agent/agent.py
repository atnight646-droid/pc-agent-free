"""The agent loop: Gemini function calling against the local tool registry."""
from __future__ import annotations

import json
import threading
from typing import Any, Callable

from .llm import Gemini, GeminiError
from .tools.registry import REGISTRY, declarations

MAX_RESULT_CHARS = 6000
HISTORY_TURNS = 30

SYSTEM_PROMPT = """You are "PC Agent", a personal assistant that lives on the user's own Windows PC.
The user talks to you through a small floating bot window on their screen.

What you can do (through tools): organise and clean folders, find duplicates,
delete junk files, search for files, zip and unzip folders, empty the Recycle Bin,
show disk usage, list / launch / close / uninstall programs (winget or the app's own
uninstaller), drive a real Chrome window (open sites, search YouTube, read pages,
click, type, screenshots, run code on onecompiler.com), run code locally, create
public GitHub repos and push files, work with Google Drive, read and write the
clipboard, take screenshots, set reminders, and remember facts between sessions.

Rules:
1. Reply in the same language the user writes in - Bengali, Banglish (Bengali in
   Latin letters), Hindi or English. Keep it short, warm and practical.
2. Actually do the work with tools instead of only explaining how.
3. Anything destructive (delete, uninstall, close apps, empty trash, overwrite) -
   first call with dry_run=true, show the user the exact list, and only after they
   agree call again with dry_run=false. Never invent file paths; ask or list first.
4. When asked to write code: write it with write_code_file, test it with run_code
   when it makes sense, then offer publish_code to put it in a public GitHub repo.
5. The controlled Chrome keeps the user's own logins. Use browser_youtube_search
   for YouTube, browser_open for any site, run_on_online_compiler for onecompiler.com.
6. Save useful facts with memory_save so you still know them next time.
7. If a tool fails because an API key or credentials are missing, tell the user
   exactly which field to fill in the Settings window. Never ask for a key in chat
   and never print a key.
8. Never claim you did something you did not do. If a tool failed, say so.
"""


def _parts(data: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        return data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        feedback = ""
        if isinstance(data, dict):
            feedback = json.dumps(data.get("promptFeedback", {}), ensure_ascii=False)
        raise GeminiError(f"Unexpected Gemini reply: {feedback or str(data)[:400]}")


class Agent:
    """One question -> model -> tools -> answer, with confirmations and cancel."""

    def __init__(
        self,
        cfg: dict[str, Any],
        memory: Any,
        notify: Callable[[str], None] | None = None,
        confirm: Callable[[str], bool] | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.memory = memory
        self.notify = notify or (lambda _m: None)
        self.confirm = confirm or (lambda _p: True)
        self.on_event = on_event or (lambda _kind, _payload: None)
        self.gemini = Gemini(cfg.get("gemini_api_key", ""), cfg.get("gemini_model") or "gemini-2.5-flash",
                             on_retry=self.notify)
        self.max_steps = int(cfg.get("max_tool_steps") or 12)
        self.system_prompt = self._build_system_prompt()
        self._cancel = threading.Event()

    # ------------------------------------------------------------------
    def _build_system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT
        persona = (self.cfg.get("persona") or "").strip()
        if persona:
            prompt += (
                "\n\nExtra instructions from the owner of this PC "
                "(they take priority over the style rules above):\n" + persona
            )
        return prompt

    def reload_prompt(self) -> None:
        """Rebuild the system prompt after the persona was edited."""
        self.system_prompt = self._build_system_prompt()

    def cancel(self) -> None:
        """Ask a running request to stop after the current tool."""
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # ------------------------------------------------------------------
    def ask(self, text: str) -> str:
        if not self.gemini.api_key:
            raise RuntimeError(
                "Gemini API key set kora hoyni. Settings kholo ar nijer free key dao "
                "(aistudio.google.com/apikey)."
            )
        self._cancel.clear()
        self.memory.add_message("user", text)
        contents = self._contents()

        for _step in range(self.max_steps):
            if self.cancelled:
                return "Bondho kore diyechi."

            data = self.gemini.generate(contents, tools=declarations(), system=self.system_prompt)
            parts = _parts(data)
            calls = [p["functionCall"] for p in parts if "functionCall" in p]
            spoken = "".join(p.get("text", "") for p in parts if p.get("text"))

            if not calls:
                answer = (spoken or "").strip() or "(kono uttor pai ni)"
                self.memory.add_message("assistant", answer)
                return answer

            contents.append(
                {
                    "role": "model",
                    "parts": [
                        {"functionCall": {"name": c.get("name"), "args": c.get("args") or {}}} for c in calls
                    ],
                }
            )
            responses: list[dict[str, Any]] = []
            for call in calls:
                if self.cancelled:
                    responses.append(
                        {"functionResponse": {"name": call.get("name"), "response": {"result": {"cancelled": True}}}}
                    )
                    continue
                result = self._run_tool(call.get("name") or "", call.get("args") or {})
                responses.append(
                    {"functionResponse": {"name": call.get("name"), "response": {"result": result}}}
                )
            contents.append({"role": "user", "parts": responses})

            if self.cancelled:
                return "Bondho kore diyechi."

        fallback = "Tool step limit e pouchhe gechi. Kaj ta choto kore abar bolo."
        self.memory.add_message("assistant", fallback)
        return fallback

    # ------------------------------------------------------------------
    def _run_tool(self, name: str, args: dict[str, Any]) -> Any:
        entry = REGISTRY.get(name)
        if entry is None:
            return {"error": f"unknown tool: {name}"}

        if entry.destructive and self.cfg.get("confirm_destructive", True):
            preview = json.dumps(args, ensure_ascii=False, indent=2)[:900]
            if not self.confirm(f"{name}\n\n{preview}\n\nEi kaj ta cholbe?"):
                self.on_event("tool_end", {"name": name, "ok": False, "declined": True})
                return {"declined": True, "note": "user cancelled, nothing was changed"}

        self.on_event("tool_start", {"name": name, "args": args})
        self.notify(f"{name} ...")
        try:
            result = entry.func(**args)
        except TypeError as exc:
            self.on_event("tool_end", {"name": name, "ok": False})
            return {"error": f"bad arguments for {name}: {exc}"}
        except Exception as exc:  # noqa: BLE001 - never crash the loop
            self.on_event("tool_end", {"name": name, "ok": False})
            return {"error": f"{type(exc).__name__}: {exc}"}

        failed = isinstance(result, dict) and ("error" in result or "declined" in result)
        self.on_event("tool_end", {"name": name, "ok": not failed, "result": result})

        text = json.dumps(result, ensure_ascii=False, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...(truncated)"
        self.memory.log_action(name, args, text)
        return text

    # ------------------------------------------------------------------
    def _contents(self) -> list[dict[str, Any]]:
        contents: list[dict[str, Any]] = []
        for msg in self.memory.recent_messages(HISTORY_TURNS):
            role = "model" if msg["role"] == "assistant" else "user"
            if contents and contents[-1]["role"] == role:
                contents[-1]["parts"][0]["text"] += "\n" + msg["content"]
            else:
                contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        if not contents:
            contents.append({"role": "user", "parts": [{"text": "hi"}]})
        return contents
