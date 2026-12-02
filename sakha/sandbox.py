"""A best-effort sandbox for running code the model wrote.

What it does:
  * a throwaway working folder per run - your real files are not in it
  * the environment is scrubbed of anything that looks like a secret
    (API keys, tokens, passwords, credentials), so generated code cannot read them
  * a hard timeout, capped output, and on POSIX also limits on memory, CPU,
    file size and open files

What it is **not**: a virtual machine. A determined program can still find its way
out, so treat this as "keeps honest code honest", not as a security boundary for
hostile code. Nothing here is enabled for arbitrary code from strangers.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH")
MAX_OUTPUT = 64_000
LANGUAGES = {
    "python": ("main.py", [sys.executable, "-I", "-B", "main.py"]),
    "node": ("main.js", ["node", "main.js"]),
    "bash": ("main.sh", ["bash", "main.sh"]),
    "sh": ("main.sh", ["bash", "main.sh"]),
}


def clean_env(workdir: str) -> dict[str, str]:
    env = {
        key: value for key, value in os.environ.items()
        if not any(marker in key.upper() for marker in SECRET_MARKERS)
    }
    env.update({
        "HOME": workdir,
        "TMPDIR": workdir,
        "TEMP": workdir,
        "TMP": workdir,
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_COLOR": "1",
    })
    return env


def _limits(timeout: int):
    """POSIX rlimits; returns None on Windows."""
    if os.name == "nt":
        return None

    def apply() -> None:  # pragma: no cover - runs in the child process
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (timeout + 2, timeout + 4))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (20 * 1024 * 1024, 20 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        try:
            resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
        except (ValueError, OSError):
            pass

    return apply


def run(
    code: str,
    language: str = "python",
    timeout: int = 20,
    files: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run *code* in the sandbox and return what it printed."""
    lang = (language or "python").strip().lower()
    if lang not in LANGUAGES:
        return {"error": f"language nei: {language}", "supported": sorted(LANGUAGES)}

    name, command = LANGUAGES[lang]
    workdir = Path(tempfile.mkdtemp(prefix="sakha-sandbox-"))
    entry = workdir / name
    entry.write_text(code or "", encoding="utf-8")

    for extra_name, extra_body in (files or {}).items():
        target = workdir / Path(extra_name).name  # never let it escape the folder
        target.write_text(str(extra_body), encoding="utf-8")

    limit = max(1, min(int(timeout or 20), 120))
    started = time.time()
    try:
        result = subprocess.run(
            command,
            cwd=str(workdir),
            env=clean_env(str(workdir)),
            capture_output=True,
            text=True,
            timeout=limit,
            preexec_fn=_limits(limit),
        )
        stdout, stderr, code_out = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired:
        return {"error": f"timeout ({limit}s)", "workdir": str(workdir), "language": lang}
    except FileNotFoundError:
        return {"error": f"{command[0]} installed nei", "workdir": str(workdir)}
    except OSError as exc:
        return {"error": str(exc), "workdir": str(workdir)}

    created = sorted(
        p.name for p in workdir.iterdir() if p.is_file() and p.name != name
    )
    return {
        "language": lang,
        "exit_code": code_out,
        "ok": code_out == 0,
        "stdout": (stdout or "")[:MAX_OUTPUT],
        "stderr": (stderr or "")[:MAX_OUTPUT],
        "seconds": round(time.time() - started, 2),
        "files_created": created,
        "workdir": str(workdir),
    }
