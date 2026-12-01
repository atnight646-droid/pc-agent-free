"""Run code locally and save source files."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from ..runtime import cfg
from .registry import B, I, OBJ, S, tool

_EXT = {
    "python": ".py",
    "py": ".py",
    "javascript": ".js",
    "js": ".js",
    "node": ".js",
    "bash": ".sh",
    "sh": ".sh",
    "powershell": ".ps1",
    "ps1": ".ps1",
    "cmd": ".bat",
    "batch": ".bat",
    "html": ".html",
    "css": ".css",
    "json": ".json",
    "sql": ".sql",
}


def _command(lang: str, path: Path) -> list[str]:
    key = lang.strip().lower()
    if key in ("python", "py", "python3"):
        return [sys.executable, str(path)]
    if key in ("javascript", "js", "node"):
        return ["node", str(path)]
    if key in ("bash", "sh", "shell"):
        return ["bash", str(path)]
    if key in ("powershell", "ps1"):
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)]
    if key in ("cmd", "batch", "bat"):
        return ["cmd", "/c", str(path)]
    raise ValueError(f"ei language local e chalate pari na: {lang}")


@tool(
    "run_code",
    "Run a code snippet on this PC and return stdout/stderr. "
    "Supported: python, javascript/node, bash, powershell, cmd.",
    OBJ(
        {
            "code": S("Source code to run"),
            "language": S("python | javascript | bash | powershell | cmd"),
            "timeout": I("Seconds before killing it (default 30)"),
        },
        required=["code", "language"],
    ),
)
def run_code(code: str, language: str, timeout: int = 30) -> dict[str, Any]:
    ext = _EXT.get(language.strip().lower(), ".txt")
    tmp = Path(tempfile.mkdtemp(prefix="pcagent-")) / f"main{ext}"
    tmp.write_text(code, encoding="utf-8")
    try:
        cmd = _command(language, tmp)
    except ValueError as exc:
        return {"error": str(exc), "saved": str(tmp)}
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=max(1, min(timeout, 120)), cwd=str(tmp.parent))
    except FileNotFoundError:
        return {"error": f"{cmd[0]} installed nei", "saved": str(tmp)}
    except subprocess.TimeoutExpired:
        return {"error": f"timeout ({timeout}s)", "saved": str(tmp)}
    return {
        "language": language,
        "exit_code": res.returncode,
        "stdout": res.stdout[-4000:],
        "stderr": res.stderr[-2000:],
        "saved": str(tmp),
    }


@tool(
    "write_code_file",
    "Write a source file to disk (default: inside the workspace folder). "
    "Use it whenever the user asks you to write code.",
    OBJ(
        {
            "path": S("File path; a bare file name goes into the workspace folder"),
            "content": S("Full file content"),
            "overwrite": B("allow replacing an existing file (default true)"),
        },
        required=["path", "content"],
    ),
)
def write_code_file(path: str, content: str, overwrite: bool = True) -> dict[str, Any]:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_absolute():
        p = Path(cfg()["workspace_dir"]) / p
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() and not overwrite:
        return {"error": f"file already exists: {p}"}
    p.write_text(content, encoding="utf-8")
    return {"saved": str(p), "bytes": p.stat().st_size, "lines": content.count("\n") + 1}


@tool(
    "read_file_text",
    "Read a text/code file from this PC (first N characters).",
    OBJ(
        {
            "path": S("File path"),
            "max_chars": I("Max characters to return (default 6000)"),
        },
        required=["path"],
    ),
)
def read_file_text(path: str, max_chars: int = 6000) -> dict[str, Any]:
    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_file():
        return {"error": f"file nei: {p}"}
    data = p.read_text(encoding="utf-8", errors="replace")
    return {"path": str(p), "truncated": len(data) > max_chars, "content": data[:max_chars]}
