"""Is there a newer Sakha? Ask GitHub, compare with the installed version."""
from __future__ import annotations

import json
from typing import Any

import requests

from . import __version__

REPO = "atnight646-droid/pc-agent-free"
RAW_VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/main/sakha/__init__.py"
API_LATEST = f"https://api.github.com/repos/{REPO}/commits?per_page=1"


def _parts(version: str) -> tuple[int, ...]:
    clean = "".join(ch if (ch.isdigit() or ch == ".") else "" for ch in version)
    bits = [int(b) for b in clean.split(".") if b.isdigit()]
    while len(bits) < 3:
        bits.append(0)
    return tuple(bits[:3])


def is_newer(remote: str, local: str) -> bool:
    return _parts(remote) > _parts(local)


def check(timeout: int = 8) -> dict[str, Any]:
    """Return {current, latest, newer, commit, url} or {error}."""
    result: dict[str, Any] = {"current": __version__, "repo": REPO}
    try:
        resp = requests.get(RAW_VERSION_URL, timeout=timeout)
        if resp.status_code == 200:
            for line in resp.text.splitlines():
                if line.startswith("__version__"):
                    result["latest"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    except requests.RequestException as exc:
        return {"error": f"network: {exc}", **result}

    try:
        commit = requests.get(API_LATEST, timeout=timeout)
        if commit.status_code == 200 and commit.json():
            info = commit.json()[0]
            result["commit"] = info.get("sha", "")[:7]
            result["commit_date"] = info.get("commit", {}).get("committer", {}).get("date", "")
    except (requests.RequestException, json.JSONDecodeError):
        pass

    latest = result.get("latest")
    if not latest:
        result["note"] = "version file ta pora gelo na"
        return result
    result["newer"] = is_newer(latest, __version__)
    result["url"] = f"https://github.com/{REPO}"
    return result


def summary() -> str:
    info = check()
    if "error" in info:
        return f"update check fail: {info['error']}"
    if info.get("newer"):
        return (f"Notun version ache: {info.get('latest')} (tomar {info['current']}). "
                f"Update: https://github.com/{REPO}")
    return f"Tumi latest version e acho ({info['current']})."
