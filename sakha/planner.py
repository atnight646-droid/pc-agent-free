"""Deep work: split a big request into steps, run them, then check the result.

The agent is good at one instruction at a time. This module gives it a longer
attention span: make a plan, work through it, keep a task list, and finally
verify that the whole thing actually answered what was asked.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

PLAN_SYSTEM = (
    "You are a planner for a Windows desktop assistant. Split the user's request into "
    "3 to 6 concrete steps, each one a single instruction the assistant can do with its "
    "tools. Reply with ONLY a JSON array of strings, no prose, no markdown fences."
)

VERIFY_SYSTEM = (
    "You check whether a multi-step job actually finished. Be blunt. If something is "
    "missing or wrong, say exactly what, in one or two sentences, then give ONE extra "
    "step that would fix it. Otherwise say DONE and nothing else."
)


def parse_plan(text: str, max_steps: int = 6) -> list[str]:
    """Pull a JSON array of steps out of whatever the model replied."""
    raw = (text or "").strip()
    start, end = raw.find("["), raw.rfind("]")
    if start >= 0 and end > start:
        raw = raw[start : end + 1]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        lines = [re.sub(r"^[\s\-\*\d\.\)]+", "", line).strip()
                 for line in text.splitlines() if line.strip()]
        data = [line for line in lines if len(line) > 8]
    if not isinstance(data, list):
        return []
    steps = [str(item).strip() for item in data if str(item).strip()]
    return steps[:max_steps]


class Planner:
    """plan -> do -> verify, on top of any ``ask`` callable."""

    def __init__(
        self,
        llm: Any,
        memory: Any,
        ask: Callable[[str], str],
        notify: Callable[[str], None] | None = None,
    ) -> None:
        self.llm = llm
        self.memory = memory
        self.ask = ask
        self.notify = notify or (lambda _m: None)

    # ------------------------------------------------------------------
    def make_plan(self, request: str, max_steps: int = 6) -> list[str]:
        reply = self.llm.chat(
            [{"role": "user", "text": f"Request: {request}\n\nGive the steps as a JSON array."}],
            system=PLAN_SYSTEM,
            temperature=0.2,
        )
        steps = parse_plan(reply.get("text") or "", max_steps)
        if not steps:
            steps = [request]
        return steps

    def run(self, request: str, max_steps: int = 6, verify: bool = True) -> dict[str, Any]:
        steps = self.make_plan(request, max_steps)
        task_id = 0
        try:
            task_id = self.memory.add_task(request, steps)
        except Exception:  # noqa: BLE001
            pass

        results: list[dict[str, Any]] = []
        for index, step in enumerate(steps, start=1):
            self.notify(f"plan {index}/{len(steps)}: {step[:80]}")
            try:
                answer = self.ask(
                    f"{step}\n\n(Eta ek boro kajer {index} no. dhap: \"{request}\")"
                )
            except Exception as exc:  # noqa: BLE001
                answer = f"[error] {exc}"
            results.append({"step": step, "answer": (answer or "")[:800]})
            if task_id:
                try:
                    self.memory.update_task(task_id, status="doing",
                                            note=f"{index}/{len(steps)} done")
                except Exception:  # noqa: BLE001
                    pass

        verdict = ""
        fix_step = ""
        if verify and results:
            verdict, fix_step = self._verify(request, results)
            if fix_step:
                self.notify(f"verify: {fix_step[:80]}")
                try:
                    answer = self.ask(fix_step)
                except Exception as exc:  # noqa: BLE001
                    answer = f"[error] {exc}"
                results.append({"step": f"(fix) {fix_step}", "answer": (answer or "")[:800]})

        if task_id:
            try:
                self.memory.update_task(task_id, status="done", note=verdict[:200])
            except Exception:  # noqa: BLE001
                pass

        return {
            "request": request,
            "task_id": task_id,
            "steps": len(results),
            "plan": steps,
            "verdict": verdict,
            "results": results,
        }

    # ------------------------------------------------------------------
    def _verify(self, request: str, results: list[dict[str, Any]]) -> tuple[str, str]:
        body = "\n\n".join(f"STEP {i}: {r['step']}\nRESULT: {r['answer']}"
                           for i, r in enumerate(results, start=1))
        try:
            reply = self.llm.chat(
                [{"role": "user", "text": f"Request: {request}\n\n{body}"}],
                system=VERIFY_SYSTEM,
                temperature=0.1,
            )
        except Exception as exc:  # noqa: BLE001
            return f"verify fail: {exc}", ""

        text = (reply.get("text") or "").strip()
        if not text:
            return "", ""
        if text.upper().startswith("DONE"):
            return "done", ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        fix = lines[-1] if lines else ""
        return text[:400], (fix if len(fix) > 10 else "")
