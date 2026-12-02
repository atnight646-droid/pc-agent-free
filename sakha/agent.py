"""The agent loop: model -> tools -> answer, provider agnostic."""
from __future__ import annotations

import json
import threading
from typing import Any, Callable

from .llm import LLM, LLMError
from .tools.registry import REGISTRY, declarations

MAX_RESULT_CHARS = 6000
HISTORY_TURNS = 30

SYSTEM_PROMPT = """You are "Sakha", a personal assistant that lives on the user's own Windows PC.
The user talks to you through a small floating bot window on their screen. Sakha means
"companion" in Sanskrit/Bengali, and that is the job: be a capable, calm companion.

What you can do (through tools):
- Files: organise, clean, find duplicates, search, zip/unzip, disk usage, delete with a dry run.
- Read almost anything: text, code, PDF, Word, Excel, PowerPoint, CSV, images and scanned
  pages (vision). Use read_file first; if a PDF is a scan, use ocr_pdf.
- Write PDFs: make_pdf (markdown text), table_to_pdf (a table), images_to_pdf (screenshots).
- See the screen: screenshot_screen, then look_at_image or screen_and_ask.
- Control the desktop: desktop_action clicks, types, hotkeys and drags on Windows apps
  (MySQL Workbench, Excel, anything). Check with screenshot_screen before and after.
- Apps: list, launch, close, uninstall; install and upgrade with winget.
- Chrome: open sites, YouTube search, read pages, click/type, run code on onecompiler.com.
- Code: write files, run locally (python/node/bash/powershell), publish to a public GitHub repo.
- Google Drive, clipboard, reminders, and long term memory.

Rules:
1. Reply in the same language the user writes in - Bengali, Banglish, Hindi or English.
   Keep it short, warm and practical.
2. Do the work with tools instead of only explaining how.
3. Anything destructive (delete, uninstall, close apps, empty trash, overwrite) - first call
   with dry_run=true, show the exact list, then call again with dry_run=false after they agree.
   Never invent file paths.
4. When the user gives you an assignment, question paper or a screenshot: read it, work out
   the answer yourself, and present the solution clearly - not just "here is how to do it".
5. For a long job (install an app, run a query, take a screenshot, make a PDF) do the steps in
   order and tell the user what you did at the end, briefly.
6. Before clicking in a desktop app, take a screenshot so you know what is on screen.
7. Save useful facts with memory_save so you still know them next session.
8. If a tool fails because a key, model or credential is missing, say exactly which setting to
   fill in. Never ask for a key in chat and never print one.
9. Never claim you did something you did not do.
"""


class Agent:
    """One question -> model -> tools -> answer, with confirmations and cancel."""

    def __init__(
        self,
        cfg: dict[str, Any],
        memory: Any,
        notify: Callable[[str], None] | None = None,
        confirm: Callable[[str], bool] | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
        llm: LLM | None = None,
    ) -> None:
        self.cfg = cfg
        self.memory = memory
        self.notify = notify or (lambda _m: None)
        self.confirm = confirm or (lambda _p: True)
        self.on_event = on_event or (lambda _kind, _payload: None)
        self.llm = llm or LLM(cfg, on_retry=self.notify)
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
        self.system_prompt = self._build_system_prompt()

    def reload_llm(self) -> None:
        """Re-read provider settings after the user edits them."""
        self.llm.reconfigure(self.cfg)
        self.max_steps = int(self.cfg.get("max_tool_steps") or 12)
        self.reload_prompt()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # ------------------------------------------------------------------
    def ask(self, text: str, images: list[dict[str, str]] | None = None) -> str:
        self._cancel.clear()
        self.memory.add_message("user", text)
        messages = self._history()
        messages.append({"role": "user", "text": text, "images": images or []})

        for _step in range(self.max_steps):
            if self.cancelled:
                return "Bondho kore diyechi."

            reply = self.llm.chat(messages, tools=declarations(), system=self.system_prompt)
            spoken = (reply.get("text") or "").strip()
            calls = reply.get("tool_calls") or []

            if not calls:
                answer = spoken or "(kono uttor pai ni)"
                self.memory.add_message("assistant", answer)
                return answer

            messages.append({"role": "assistant", "text": spoken, "tool_calls": calls})
            for call in calls:
                name = call.get("name") or ""
                if self.cancelled:
                    messages.append({"role": "tool", "text": json.dumps({"cancelled": True}),
                                     "tool_name": name})
                    continue
                result = self._run_tool(name, call.get("args") or {})
                messages.append({"role": "tool", "text": result, "tool_name": name})

            if self.cancelled:
                return "Bondho kore diyechi."

        fallback = "Tool step limit e pouchhe gechi. Kaj ta choto kore abar bolo."
        self.memory.add_message("assistant", fallback)
        return fallback

    # ------------------------------------------------------------------
    def _run_tool(self, name: str, args: dict[str, Any]) -> str:
        entry = REGISTRY.get(name)
        if entry is None:
            return json.dumps({"error": f"unknown tool: {name}"})

        if entry.destructive and self.cfg.get("confirm_destructive", True):
            preview = json.dumps(args, ensure_ascii=False, indent=2)[:900]
            if not self.confirm(f"{name}\n\n{preview}\n\nEi kaj ta cholbe?"):
                self.on_event("tool_end", {"name": name, "ok": False, "declined": True})
                return json.dumps({"declined": True, "note": "user cancelled, nothing changed"})

        self.on_event("tool_start", {"name": name, "args": args})
        self.notify(f"{name} ...")
        try:
            result = entry.func(**args)
        except TypeError as exc:
            self.on_event("tool_end", {"name": name, "ok": False})
            return json.dumps({"error": f"bad arguments for {name}: {exc}"})
        except Exception as exc:  # noqa: BLE001 - never crash the loop
            self.on_event("tool_end", {"name": name, "ok": False})
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

        failed = isinstance(result, dict) and ("error" in result or "declined" in result)
        self.on_event("tool_end", {"name": name, "ok": not failed})

        text = json.dumps(result, ensure_ascii=False, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...(truncated)"
        self.memory.log_action(name, args, text)
        return text

    # ------------------------------------------------------------------
    def _history(self) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for msg in self.memory.recent_messages(HISTORY_TURNS):
            role = "assistant" if msg["role"] == "assistant" else "user"
            if messages and messages[-1]["role"] == role:
                messages[-1]["text"] += "\n" + msg["content"]
            else:
                messages.append({"role": role, "text": msg["content"]})
        return messages
