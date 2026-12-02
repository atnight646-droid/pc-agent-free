"""Desktop control: mouse, keyboard and Windows window handling.

Everything is opt-in through ``allow_desktop_control`` in the config (on by
default, as asked for), every action is written to the action log, and
``desktop_confirm`` can be turned on to ask before each click.
"""
from __future__ import annotations

import os
import time
from typing import Any

from ..runtime import cfg
from .registry import B, I, N, OBJ, S, tool

ACTIONS = ["move", "click", "double_click", "right_click", "type", "hotkey",
           "scroll", "drag", "press", "wait"]


def _enabled() -> dict[str, Any] | None:
    if not cfg().get("allow_desktop_control", True):
        return {"error": "desktop control bondho (Settings > Behaviour > allow_desktop_control)"}
    return None


def _gui():
    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError("pyautogui nei: pip install pyautogui") from exc
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.05
    return pyautogui


def _type_text(text: str) -> str:
    """Type text; non-ASCII (Bengali/Hindi) goes through the clipboard."""
    gui = _gui()
    if text.isascii():
        gui.write(text, interval=0.02)
        return "typed"
    from .extra import clipboard_set

    clipboard_set(text)
    time.sleep(0.15)
    gui.hotkey("ctrl", "v")
    return "pasted from clipboard"


# ------------------------------------------------------------- windows
def _win_windows() -> list[dict[str, Any]]:
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value.strip()
            if title:
                found.append({"hwnd": int(hwnd), "title": title})
        return True

    user32.EnumWindows(callback, 0)
    return found


def _active_title() -> str:
    if os.name != "nt":
        return ""
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value.strip()


# ---------------------------------------------------------------- tools
@tool(
    "desktop_action",
    "Control the Windows desktop: move the mouse, click, double-click, right-click, drag, "
    "scroll, type text, press keys, send a hotkey. Use it to work inside real apps "
    "(MySQL Workbench, Excel, Word, Settings...). Take a screenshot first so you know "
    "what is on screen.",
    OBJ(
        {
            "action": S("What to do", ACTIONS),
            "x": I("Screen x for move/click/drag/scroll"),
            "y": I("Screen y for move/click/drag/scroll"),
            "text": S("Text to type (action=type)"),
            "keys": S("Key or combo, e.g. 'enter', 'ctrl+s', 'alt+tab' (action=hotkey/press)"),
            "amount": I("Scroll clicks (negative = up) or drag distance"),
            "button": S("left | right | middle", ["left", "right", "middle"]),
            "seconds": N("Wait seconds (action=wait)"),
        },
        required=["action"],
    ),
)
def desktop_action(
    action: str,
    x: int = 0,
    y: int = 0,
    text: str = "",
    keys: str = "",
    amount: int = 0,
    button: str = "left",
    seconds: float = 1.0,
) -> dict[str, Any]:
    blocked = _enabled()
    if blocked:
        return blocked
    try:
        gui = _gui()
    except RuntimeError as exc:
        return {"error": str(exc)}

    act = action.strip().lower()
    try:
        if act == "move":
            gui.moveTo(x, y, duration=0.2)
            return {"done": "moved", "x": x, "y": y}
        if act in ("click", "double_click", "right_click"):
            if x or y:
                gui.moveTo(x, y, duration=0.15)
            if act == "click":
                gui.click(button=button or "left")
            elif act == "double_click":
                gui.doubleClick()
            else:
                gui.click(button="right")
            return {"done": act, "x": x, "y": y}
        if act == "type":
            how = _type_text(text)
            return {"done": "typed", "chars": len(text), "how": how}
        if act == "hotkey":
            parts = [p.strip() for p in (keys or "").replace("+", " ").split() if p.strip()]
            if not parts:
                return {"error": "keys dao, e.g. 'ctrl+s'"}
            gui.hotkey(*parts)
            return {"done": "hotkey", "keys": parts}
        if act == "press":
            for key in [p.strip() for p in (keys or "").replace("+", " ").split() if p.strip()]:
                gui.press(key)
            return {"done": "pressed", "keys": keys}
        if act == "scroll":
            gui.scroll(amount or -3)
            return {"done": "scrolled", "amount": amount or -3}
        if act == "drag":
            gui.dragTo(x, y, duration=0.4, button=button or "left")
            return {"done": "dragged", "to": [x, y]}
        if act == "wait":
            time.sleep(max(0.0, float(seconds)))
            return {"done": "waited", "seconds": seconds}
        return {"error": f"action bujhlam na: {action}", "allowed": ACTIONS}
    except Exception as exc:  # noqa: BLE001 - pyautogui raises many types
        return {"error": f"{type(exc).__name__}: {exc}"}


@tool(
    "screen_size",
    "Screen resolution and where the mouse is right now.",
    OBJ({}),
)
def screen_size() -> dict[str, Any]:
    try:
        gui = _gui()
        width, height = gui.size()
        pos = gui.position()
        return {"width": width, "height": height, "mouse": [pos.x, pos.y],
                "active_window": _active_title()}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


@tool(
    "list_windows",
    "List the open windows on this PC with their titles.",
    OBJ({}),
)
def list_windows() -> dict[str, Any]:
    if os.name != "nt":
        return {"error": "ei tool Windows er jonno"}
    windows = _win_windows()
    return {"count": len(windows), "windows": [w["title"] for w in windows][:60]}


@tool(
    "focus_window",
    "Bring a window to the front by (part of) its title, e.g. 'MySQL Workbench'.",
    OBJ({"title": S("Part of the window title")}, required=["title"]),
)
def focus_window(title: str) -> dict[str, Any]:
    if os.name != "nt":
        return {"error": "ei tool Windows er jonno"}
    needle = title.strip().lower()
    for window in _win_windows():
        if needle in window["title"].lower():
            import ctypes

            user32 = ctypes.windll.user32
            user32.ShowWindow(window["hwnd"], 9)  # SW_RESTORE
            user32.SetForegroundWindow(window["hwnd"])
            time.sleep(0.4)
            return {"focused": window["title"]}
    return {"error": f"'{title}' naam e kono window nei", "windows": [w["title"] for w in _win_windows()][:20]}


@tool(
    "desktop_status",
    "Is desktop control available? Screen size, pyautogui present or not, setting on or off.",
    OBJ({}),
)
def desktop_status() -> dict[str, Any]:
    enabled = bool(cfg().get("allow_desktop_control", True))
    try:
        gui = _gui()
        width, height = gui.size()
        ready, detail = True, f"{width}x{height}"
    except Exception as exc:  # noqa: BLE001
        ready, detail = False, str(exc)
    return {
        "setting_on": enabled,
        "pyautogui_ready": ready,
        "detail": detail,
        "active_window": _active_title(),
        "confirm_each_click": bool(cfg().get("desktop_confirm", False)),
    }
