"""The agent loop: model -> tools -> answer, provider agnostic and fast.

* streams text to the window while the model writes
* runs independent tools in parallel (stateful ones stay in order)
* keeps a rolling summary of the conversation, so memory stays long but the
  prompt stays short
* remembers the owner's notes and open tasks in the system prompt
"""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from .llm import LLM, LLMError
from .tools.registry import REGISTRY, declarations

MAX_RESULT_CHARS = 5000
HISTORY_TURNS = 24
SUMMARISE_AFTER = 40
KEEP_AFTER_SUMMARY = 20

# tools that must not run concurrently with each other
STATEFUL_PREFIXES = ("browser_", "desktop_", "drive_", "screen_", "run_on_online", "focus_window")

SYSTEM_PROMPT = """You are "Sakha", a personal assistant that lives on the user's own Windows PC.
Sakha means "companion" in Sanskrit/Bengali: capable, calm, quick.

What you can do (through tools):
- Files: organise, clean, find duplicates, search, zip/unzip, disk usage, delete with a dry run.
- Read almost anything: text, code, PDF, Word, Excel, PowerPoint, CSV, images, scanned pages.
- Write PDFs: make_pdf (markdown), table_to_pdf (a table), images_to_pdf (screenshots).
- See the screen: screenshot_screen, look_at_image, screen_and_ask.
- Control the desktop: desktop_action clicks, types, hotkeys, drags in real apps.
- Apps: list, launch, close, uninstall, install and upgrade with winget.
- Chrome: open sites, YouTube search, read pages, click/type, run code on onecompiler.com.
- Code: write files, run locally, publish to a public GitHub repo.
- Google Drive, clipboard, reminders, tasks (task_add / task_list / task_update) and memory.

Rules:
1. Reply in the same language the user writes in - Bengali, Banglish, Hindi or English.
   Be short, warm and practical.
2. Do the work with tools instead of only explaining how.
3. Anything destructive: dry_run first, show the list, then run it after they agree.
4. For a big job, first call task_add with the steps, then work through them and call
   task_update as you finish each one. Never lose track of a long job.
5. When given an assignment, question paper or screenshot: read it, solve it yourself,
   and present the answer clearly.
6. Before clicking in a desktop app, take a screenshot so you know what is on screen.
7. Save durable facts with memory_save. Use memory_search to recall something old.
8. If a tool fails because a key, model or credential is missing, say exactly which
   setting to fill in. Never ask for a key in chat and never print one.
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
        self.max_steps = int(cfg.get("max_tool_steps") or 20)
        self.system_prompt = self._build_system_prompt()
        self._cancel = threading.Event()
        self._summarising = threading.Event()
        self._depth = 0

    # ------------------------------------------------------------------
    def _memory_block(self) -> str:
        parts: list[str] = []
        try:
            summary = self.memory.latest_summary()
        except Exception:  # noqa: BLE001
            summary = None
        if summary:
            parts.append("What happened before (summary):\n" + summary["text"])
        try:
            notes = self.memory.list_notes()
        except Exception:  # noqa: BLE001
            notes = {}
        if notes:
            lines = [f"- {k}: {v}" for k, v in list(notes.items())[:25]]
            parts.append("Remembered facts:\n" + "\n".join(lines))
        try:
            open_tasks = self.memory.list_tasks(status="open", limit=5)
        except Exception:  # noqa: BLE001
            open_tasks = []
        if open_tasks:
            lines = [f"- #{t['id']} {t['title']} (steps: {len(t['steps'])})" for t in open_tasks]
            parts.append("Open tasks:\n" + "\n".join(lines))
        try:
            from . import lessons

            learned = lessons.prompt_block()
            if learned:
                parts.append(learned)
        except Exception:  # noqa: BLE001
            pass
        return "\n\n".join(parts)

    def _build_system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT
        persona = (self.cfg.get("persona") or "").strip()
        if persona:
            prompt += ("\n\nExtra instructions from the owner of this PC "
                       "(they take priority over the style rules above):\n" + persona)
        memory_block = self._memory_block()
        if memory_block:
            prompt += "\n\n" + memory_block
        return prompt

    def reload_prompt(self) -> None:
        self.system_prompt = self._build_system_prompt()

    def reload_llm(self) -> None:
        self.llm.reconfigure(self.cfg)
        self.max_steps = int(self.cfg.get("max_tool_steps") or 20)
        self.reload_prompt()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # ------------------------------------------------------------------
    def ask(self, text: str, images: list[dict[str, str]] | None = None,
            on_text: Callable[[str], None] | None = None) -> str:
        """Public entry point.

        The planner calls this again from inside a tool, so nested calls are tracked:
        they still do the work, but they do not write to the chat history twice.
        """
        nested = self._depth > 0
        self._depth += 1
        try:
            return self._ask(text, images, on_text, nested)
        finally:
            self._depth -= 1

    def _ask(self, text: str, images: list[dict[str, str]] | None = None,
             on_text: Callable[[str], None] | None = None, nested: bool = False) -> str:
        self._cancel.clear()
        if not nested:
            self.memory.add_message("user", text)
        self.reload_prompt()  # pick up new notes/tasks
        messages = self._history()
        messages.append({"role": "user", "text": text, "images": images or []})

        for _step in range(self.max_steps):
            if self.cancelled:
                return "Bondho kore diyechi."

            reply = self.llm.chat(messages, tools=declarations(), system=self.system_prompt,
                                  on_text=on_text)
            spoken = (reply.get("text") or "").strip()
            calls = reply.get("tool_calls") or []

            if not calls:
                answer = spoken or "(kono uttor pai ni)"
                if not nested:
                    self.memory.add_message("assistant", answer)
                self._maybe_summarise()
                return answer

            messages.append({"role": "assistant", "text": spoken, "tool_calls": calls})
            results = self._run_tools(calls)
            for name, result in results:
                messages.append({"role": "tool", "text": result, "tool_name": name})

            if self.cancelled:
                return "Bondho kore diyechi."

        fallback = "Step limit e pouchhe gechi. Kaj ta choto kore abar bolo, ba 'cholte thako' bolo."
        if not nested:
            self.memory.add_message("assistant", fallback)
        self._maybe_summarise()
        return fallback

    # ------------------------------------------------------------------
    def _run_tools(self, calls: list[dict[str, Any]]) -> list[tuple[str, str]]:
        names = [c.get("name") or "" for c in calls]
        stateful = any(n.startswith(STATEFUL_PREFIXES) for n in names)
        needs_confirm = any(
            REGISTRY.get(n) is not None and REGISTRY[n].destructive
            and self.cfg.get("confirm_destructive", True)
            for n in names
        )
        if len(calls) > 1 and not stateful and not needs_confirm:
            with ThreadPoolExecutor(max_workers=min(4, len(calls))) as pool:
                futures = [pool.submit(self._run_tool, c.get("name") or "", c.get("args") or {})
                           for c in calls]
                return [(name, fut.result()) for name, fut in zip(names, futures)]

        return [(n, self._run_tool(n, c.get("args") or {})) for n, c in zip(names, calls)]

    def _run_tool(self, name: str, args: dict[str, Any]) -> str:
        entry = REGISTRY.get(name)
        if entry is None:
            return json.dumps({"error": f"unknown tool: {name}"})

        if entry.destructive and self.cfg.get("confirm_destructive", True):
            preview = json.dumps(args, ensure_ascii=False, indent=2)[:800]
            if not self.confirm(f"{name}\n\n{preview}\n\nEi kaj ta cholbe?"):
                self.on_event("tool_end", {"name": name, "ok": False, "declined": True})
                return json.dumps({"declined": True, "note": "user cancelled, nothing changed"})

        self.on_event("tool_start", {"name": name, "args": args})
        self.notify(f"{name} ...")
        try:
            from . import usage

            usage.bump("tool_calls")
        except Exception:  # noqa: BLE001
            pass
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
        if failed and isinstance(result, dict) and result.get("error"):
            try:
                from . import lessons

                lessons.record_failure(name, str(result["error"]))
            except Exception:  # noqa: BLE001
                pass

        text = json.dumps(result, ensure_ascii=False, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...(truncated)"
        try:
            self.memory.log_action(name, args, text)
        except Exception:  # noqa: BLE001
            pass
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

    # ------------------------------------------------------------------
    def _maybe_summarise(self) -> None:
        """Fold old turns into a summary so memory stays long but the prompt small."""
        if self._summarising.is_set():
            return
        try:
            total = self.memory.count_messages()
        except Exception:  # noqa: BLE001
            return
        if total < SUMMARISE_AFTER:
            return

        self._summarising.set()

        def worker() -> None:
            try:
                latest = self.memory.latest_summary()
                after = latest["up_to_id"] if latest else 0
                old = self.memory.messages_after(after, limit=SUMMARISE_AFTER * 2)
                if len(old) < 10:
                    return
                cut = old[:-KEEP_AFTER_SUMMARY] if len(old) > KEEP_AFTER_SUMMARY else []
                if not cut:
                    return
                transcript = "\n".join(f"{m['role']}: {m['content'][:400]}" for m in cut)
                prompt = [
                    {"role": "system", "text": ""},
                    {"role": "user", "text":
                        "Ei purono kothopokothon ta 8 tar beshi bullet e songkhepe likho. "
                        "Naam, file path, kaj, siddhanto ar kholar somosto tothyo rakho. "
                        "Bangla ba je bhasha te chilo sei bhasha te likho.\n\n" + transcript[:12000]},
                ]
                reply = self.llm.chat(prompt, system="You compress conversations. Be factual.")
                text = (reply.get("text") or "").strip()
                if text:
                    if latest:
                        text = latest["text"] + "\n" + text
                    self.memory.add_summary(text[-6000:], cut[-1]["id"])
                    self.memory.prune_messages(keep_last=max(120, KEEP_AFTER_SUMMARY * 4))
            except Exception:  # noqa: BLE001 - memory is best effort, never fatal
                pass
            finally:
                self._summarising.clear()

        threading.Thread(target=worker, daemon=True).start()
