"""Windows app tools: list, launch, close, uninstall (registry based)."""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .registry import B, I, OBJ, S, tool

try:  # Windows only
    import winreg  # type: ignore
except ImportError:  # pragma: no cover - running on Linux/macOS
    winreg = None  # type: ignore

_UNINSTALL_KEYS = [
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
]

_START_MENUS = [
    r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
    os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
]

_KNOWN = {
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "cmd": ["cmd.exe"],
    "terminal": ["wt.exe", "cmd.exe"],
    "vscode": [r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
               r"C:\Program Files\Microsoft VS Code\Code.exe"],
    "word": ["winword.exe"],
    "excel": ["excel.exe"],
    "spotify": [r"%APPDATA%\Spotify\Spotify.exe"],
}


def _windows_only() -> dict[str, Any] | None:
    if os.name != "nt":
        return {"error": "ei tool Windows er jonno (os.name != nt)"}
    return None


def _installed() -> list[dict[str, str]]:
    """Read installed programs from the uninstall registry keys."""
    if winreg is None:
        return []
    out: list[dict[str, str]] = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub in _UNINSTALL_KEYS:
            try:
                key = winreg.OpenKey(hive, sub)
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    name = winreg.EnumKey(key, i)
                    with winreg.OpenKey(key, name) as sk:
                        def val(n: str) -> str:
                            try:
                                return str(winreg.QueryValueEx(sk, n)[0])
                            except OSError:
                                return ""

                        display = val("DisplayName")
                        if not display:
                            continue
                        out.append(
                            {
                                "name": display,
                                "version": val("DisplayVersion"),
                                "publisher": val("Publisher"),
                                "uninstall": val("QuietUninstallString") or val("UninstallString"),
                                "icon": val("DisplayIcon"),
                            }
                        )
                except OSError:
                    continue
    out.sort(key=lambda x: x["name"].lower())
    return out


def _match(name: str) -> dict[str, str] | None:
    q = name.strip().lower()
    apps = _installed()
    exact = [a for a in apps if a["name"].lower() == q]
    if exact:
        return exact[0]
    part = [a for a in apps if q in a["name"].lower()]
    return part[0] if part else None


@tool(
    "list_installed_apps",
    "List programs installed on this Windows PC (from the registry). "
    "Use it to find the exact name before uninstalling or launching.",
    OBJ(
        {
            "search": S("Optional text filter, e.g. 'toolbar'"),
            "limit": I("Max results (default 60)"),
        }
    ),
)
def list_installed_apps(search: str = "", limit: int = 60) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    apps = _installed()
    if search:
        apps = [a for a in apps if search.lower() in a["name"].lower()]
    return {
        "count": len(apps),
        "apps": [{"name": a["name"], "version": a["version"], "publisher": a["publisher"]} for a in apps[:limit]],
    }


@tool(
    "launch_app",
    "Open a program on this PC by name (e.g. 'chrome', 'notepad', 'spotify') "
    "or by full exe path. Tries Start Menu shortcuts, PATH and the registry.",
    OBJ({"name": S("App name or full path to .exe")}, required=["name"]),
)
def launch_app(name: str) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    key = name.strip().strip('"')
    lower = key.lower()

    # 1) direct path
    cand = Path(os.path.expandvars(key))
    if cand.is_file():
        os.startfile(str(cand))  # type: ignore[attr-defined]
        return {"launched": key, "how": "direct path"}

    # 2) known map
    for exe in _KNOWN.get(lower, []):
        expanded = os.path.expandvars(exe)
        if os.path.isabs(expanded):
            if Path(expanded).is_file():
                os.startfile(expanded)  # type: ignore[attr-defined]
                return {"launched": key, "how": "known path"}
        elif shutil.which(expanded):
            subprocess.Popen([expanded], shell=False)
            return {"launched": key, "how": "PATH"}

    # 3) PATH
    found = shutil.which(key) or shutil.which(key + ".exe")
    if found:
        subprocess.Popen([found], shell=False)
        return {"launched": key, "how": "PATH"}

    # 4) Start Menu shortcuts
    for menu in _START_MENUS:
        base = Path(os.path.expandvars(menu))
        if not base.exists():
            continue
        for lnk in base.rglob("*.lnk"):
            if lower in lnk.stem.lower():
                os.startfile(str(lnk))  # type: ignore[attr-defined]
                return {"launched": lnk.stem, "how": "start menu", "shortcut": str(lnk)}

    # 5) registry icon path
    hit = _match(key)
    if hit and hit.get("icon"):
        icon = hit["icon"].split(",")[0].strip('"')
        if Path(icon).is_file():
            os.startfile(icon)  # type: ignore[attr-defined]
            return {"launched": hit["name"], "how": "registry icon"}

    # 6) let the shell try
    subprocess.Popen(f'start "" "{key}"', shell=True)
    return {"launched": key, "how": "shell start (best effort)"}


@tool(
    "close_app",
    "Force-close running programs whose exe name matches (e.g. 'chrome' or 'chrome.exe').",
    OBJ({"process_name": S("Process/exe name, e.g. chrome.exe")}, required=["process_name"]),
    destructive=True,
)
def close_app(process_name: str) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    exe = process_name.strip()
    if not exe.lower().endswith(".exe"):
        exe += ".exe"
    res = subprocess.run(["taskkill", "/IM", exe, "/F"], capture_output=True, text=True, timeout=60)
    return {"exit_code": res.returncode, "output": (res.stdout + res.stderr)[:600]}


@tool(
    "list_running_apps",
    "List running programs with memory use, biggest first.",
    OBJ({"limit": I("Max rows (default 25)")}),
)
def list_running_apps(limit: int = 25) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    res = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=60
    )
    rows = list(csv.reader(io.StringIO(res.stdout)))
    parsed: list[tuple[int, str, str]] = []
    for r in rows:
        if len(r) < 5:
            continue
        try:
            mem = int(r[4].replace(",", "").replace(" K", "").strip() or 0)
        except ValueError:
            mem = 0
        parsed.append((mem, r[0], r[1]))
    parsed.sort(reverse=True)
    return {"apps": [{"name": n, "pid": p, "memory_mb": round(m / 1024)} for m, n, p in parsed[:limit]]}


@tool(
    "uninstall_app",
    "Uninstall a program by name. DESTRUCTIVE: it runs the app's own uninstaller, "
    "which may show its own window. Confirm with the user first.",
    OBJ(
        {
            "name": S("Program name as shown in 'Apps & features'"),
            "silent": B("try the quiet uninstall switch if one exists (default false)"),
        },
        required=["name"],
    ),
    destructive=True,
)
def uninstall_app(name: str, silent: bool = False) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    hit = _match(name)
    if not hit:
        return {"error": f"'{name}' registry te pai ni. list_installed_apps diye exact naam dekho."}
    cmd = hit.get("uninstall") or ""
    if not cmd:
        return {"error": f"{hit['name']} er uninstall command nei (MS Store app hote pare)."}
    if not silent:
        cmd = cmd.replace("/quiet", "").replace("/S", "")
    subprocess.Popen(cmd, shell=True)
    return {
        "started": hit["name"],
        "command": cmd[:300],
        "note": "uninstaller chalu hoyeche; onno window khuluk ba na, PC screen e dekho.",
    }


# ------------------------------------------------------------------ winget
def _winget_available() -> bool:
    return shutil.which("winget") is not None


def _winget(*args: str, timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["winget", *args, "--accept-source-agreements", "--accept-package-agreements"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


@tool(
    "winget_search",
    "Search the winget catalogue (the Windows package manager) for an app. "
    "Use it to find the exact package id before installing or uninstalling.",
    OBJ(
        {
            "query": S("App name, e.g. 'vlc'"),
            "limit": I("Max result lines (default 20)"),
        },
        required=["query"],
    ),
)
def winget_search(query: str, limit: int = 20) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    if not _winget_available():
        return {"error": "winget nei. Microsoft Store theke 'App Installer' install koro."}
    res = _winget("search", query)
    lines = [ln.rstrip() for ln in (res.stdout or "").splitlines() if ln.strip()]
    return {"query": query, "output": lines[:limit], "note": "Id column tai package id"}


@tool(
    "winget_install",
    "Install an app with winget. DESTRUCTIVE: it changes what is installed on this PC.",
    OBJ({"package_id": S("Exact winget package id, e.g. VideoLAN.VLC")}, required=["package_id"]),
    destructive=True,
)
def winget_install(package_id: str) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    if not _winget_available():
        return {"error": "winget nei"}
    res = _winget("install", "--id", package_id.strip(), "--silent", "--exact")
    return {
        "package": package_id,
        "exit_code": res.returncode,
        "output": (res.stdout + res.stderr)[-1500:],
    }


@tool(
    "winget_uninstall",
    "Uninstall an app with winget (by package id or name). DESTRUCTIVE.",
    OBJ({"target": S("Package id (preferred) or app name")}, required=["target"]),
    destructive=True,
)
def winget_uninstall(target: str) -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    if not _winget_available():
        return {"error": "winget nei"}
    res = _winget("uninstall", "--id", target.strip(), "--exact", "--silent")
    if res.returncode != 0:
        res = _winget("uninstall", target.strip(), "--silent")
    return {
        "target": target,
        "exit_code": res.returncode,
        "output": (res.stdout + res.stderr)[-1500:],
    }


@tool(
    "winget_upgrade_all",
    "Upgrade every installed app that winget can update. DESTRUCTIVE (changes software).",
    OBJ({}),
    destructive=True,
)
def winget_upgrade_all() -> dict[str, Any]:
    err = _windows_only()
    if err:
        return err
    if not _winget_available():
        return {"error": "winget nei"}
    res = _winget("upgrade", "--all", "--silent", timeout=900)
    return {"exit_code": res.returncode, "output": (res.stdout + res.stderr)[-2000:]}
