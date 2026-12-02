"""Global hotkey (Windows): press Ctrl+Alt+Space anywhere to open Sakha.

Uses the Win32 ``RegisterHotKey`` API through ctypes, so there is no extra
dependency. On other platforms the module simply reports "not available" and
the app carries on.
"""
from __future__ import annotations

import os
import threading
from typing import Callable

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000

_KEYS = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT,
    "shift": MOD_SHIFT, "win": MOD_WIN, "windows": MOD_WIN, "super": MOD_WIN,
}
_CODES = {
    "space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
}


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+space' -> (modifiers, virtual_key_code)."""
    parts = [p.strip().lower() for p in (text or "").replace("-", "+").split("+") if p.strip()]
    if not parts:
        raise ValueError("hotkey khali")
    mods = 0
    key: int | None = None
    for part in parts:
        if part in _KEYS:
            mods |= _KEYS[part]
        elif part in _CODES:
            key = _CODES[part]
        elif len(part) == 1 and part.isalnum():
            key = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            key = 0x70 + int(part[1:]) - 1
        else:
            raise ValueError(f"'{part}' bujhlam na")
    if key is None:
        raise ValueError("ekta main key dao, e.g. ctrl+alt+space")
    return mods | MOD_NOREPEAT, key


def available() -> tuple[bool, str]:
    if os.name != "nt":
        return False, "global hotkey shudhu Windows e (os.name != nt)"
    return True, "win32 RegisterHotKey"


class HotkeyListener:
    """One background thread waiting for a single hotkey."""

    def __init__(self, combo: str, callback: Callable[[], None]) -> None:
        self.combo = combo
        self.callback = callback
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.error = ""

    def start(self) -> bool:
        ok, _why = available()
        if not ok:
            self.error = _why
            return False
        try:
            parse_hotkey(self.combo)
        except ValueError as exc:
            self.error = str(exc)
            return False
        self._thread = threading.Thread(target=self._run, name="sakha-hotkey", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        mods, key = parse_hotkey(self.combo)
        if not user32.RegisterHotKey(None, 1, mods, key):
            self.error = "RegisterHotKey fail (onno app already ei hotkey use korche?)"
            return
        try:
            msg = wintypes.MSG()
            while not self._stop.is_set():
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
                    if msg.message == WM_HOTKEY:
                        try:
                            self.callback()
                        except Exception:  # noqa: BLE001
                            pass
                self._stop.wait(0.15)
        finally:
            user32.UnregisterHotKey(None, 1)
