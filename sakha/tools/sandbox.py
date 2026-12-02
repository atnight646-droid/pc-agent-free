"""Sandbox tool: run code the model wrote, away from your real files."""
from __future__ import annotations

from typing import Any

from ..sandbox import LANGUAGES, run
from .registry import I, OBJ, S, tool


@tool(
    "sandbox_run",
    "Run code in a throwaway sandbox: a temp folder, no secrets in the environment, "
    "a timeout and capped output. Use it to test code you wrote before touching real files.",
    OBJ(
        {
            "code": S("The code to run"),
            "language": S("python | node | bash (default python)"),
            "timeout": I("Seconds before it is killed (default 20, max 120)"),
        },
        required=["code"],
    ),
)
def sandbox_run(code: str, language: str = "python", timeout: int = 20) -> dict[str, Any]:
    result = run(code, language=language, timeout=timeout)
    result["supported"] = sorted(LANGUAGES)
    return result


@tool(
    "sandbox_check",
    "Quick check that the sandbox itself works (prints a hello and a number).",
    OBJ({}),
)
def sandbox_check() -> dict[str, Any]:
    probe = "print('sandbox ok')\nprint(6 * 7)\n"
    result = run(probe, "python", timeout=15)
    result["healthy"] = bool(result.get("ok")) and "sandbox ok" in (result.get("stdout") or "")
    return result
