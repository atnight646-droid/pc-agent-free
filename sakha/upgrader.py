"""In-app upgrade: check GitHub, download the installer, run it.

The heavy lifting is still the user's choice - we never install silently. On
Windows the downloaded ``SakhaSetup.exe`` is started with ``/SILENT`` so it can
replace the running copy without a dozen dialogs; on other platforms we just say
where the file landed.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import requests

from . import __version__
from .config import app_dir
from .updater import check as check_update

SETUP_URL = (
    "https://github.com/atnight646-droid/pc-agent-free/"
    "releases/latest/download/SakhaSetup.exe"
)


def download(timeout: int = 180) -> dict[str, Any]:
    """Fetch the latest installer into the app folder."""
    target = app_dir() / "updates"
    target.mkdir(parents=True, exist_ok=True)
    dest = target / "SakhaSetup.exe"
    try:
        with requests.get(SETUP_URL, stream=True, timeout=timeout) as resp:
            if resp.status_code != 200:
                return {"error": f"download {resp.status_code}", "url": SETUP_URL}
            total = int(resp.headers.get("Content-Length") or 0)
            written = 0
            with open(dest, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        fh.write(chunk)
                        written += len(chunk)
    except requests.RequestException as exc:
        return {"error": f"network: {exc}", "url": SETUP_URL}

    if written < 100_000:  # a real installer is megabytes; anything tiny is an error page
        return {"error": f"file ta khub choto ({written} bytes) - release ekhono nei", "path": str(dest)}
    return {"path": str(dest), "bytes": written, "expected": total}


def run_installer(path: str) -> dict[str, Any]:
    """Start the installer. Silent on Windows, manual everywhere else."""
    file = Path(path)
    if not file.is_file():
        return {"error": f"installer nei: {file}"}
    try:
        if os.name == "nt":
            subprocess.Popen([str(file), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
            return {"started": True, "mode": "silent", "path": str(file)}
        subprocess.Popen([sys.executable, "-c", "pass"])  # keep it dependency free
        return {"started": False, "mode": "manual", "path": str(file),
                "note": "ei platform e installer nijei kholo"}
    except OSError as exc:
        return {"error": str(exc), "path": str(file)}


def upgrade(auto_install: bool = False) -> dict[str, Any]:
    """Check, download, and optionally run the new version."""
    info = check_update()
    if "error" in info:
        return {"stage": "check", **info}
    if not info.get("newer"):
        return {"stage": "check", "up_to_date": True, "current": __version__,
                "latest": info.get("latest")}

    got = download()
    if "error" in got:
        return {"stage": "download", "latest": info.get("latest"), **got}

    result: dict[str, Any] = {
        "stage": "downloaded",
        "current": __version__,
        "latest": info.get("latest"),
        **got,
    }
    if auto_install:
        result["install"] = run_installer(got["path"])
    else:
        result["hint"] = "chalu korte: SakhaSetup.exe double-click koro"
    return result


def notice() -> str:
    """One line for the chat at startup (empty when there is nothing to say)."""
    try:
        info = check_update()
    except Exception:  # noqa: BLE001
        return ""
    if info.get("newer"):
        return (f"Notun version ache: {info.get('latest')} (tomar {info.get('current')}). "
                "Update korte: sakha --upgrade")
    return ""
