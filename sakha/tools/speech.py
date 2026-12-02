"""Speak out loud, and (best effort) listen.

Uses the speech engine that already ships with Windows, through PowerShell, so
there is no extra package and nothing is uploaded. On other systems the tools say
so plainly instead of pretending.
"""
from __future__ import annotations

import os
import subprocess
from typing import Any

from .registry import I, OBJ, S, tool


def _powershell(script: str, timeout: int = 60) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "ei tool Windows er jonno (System.Speech)"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    if result.returncode != 0:
        return False, (result.stderr or result.stdout or "powershell fail")[:300]
    return True, (result.stdout or "").strip()


@tool(
    "speak",
    "Say something out loud on this PC (Windows speech engine).",
    OBJ(
        {
            "text": S("What to say"),
            "rate": I("Speed, -10 (slow) to 10 (fast), default 0"),
        },
        required=["text"],
    ),
)
def speak(text: str, rate: int = 0) -> dict[str, Any]:
    clean = (text or "").strip()
    if not clean:
        return {"error": "kono text nei"}
    safe = clean[:600].replace("'", "''")
    speed = max(-10, min(int(rate or 0), 10))
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Rate = {speed}; "
        f"$s.Speak('{safe}')"
    )
    ok, detail = _powershell(script, timeout=max(30, len(clean) // 10))
    return {"spoken": ok, "chars": len(clean), "error": "" if ok else detail}


@tool(
    "listen",
    "Listen to the microphone for a few seconds and return what it heard "
    "(Windows only, needs a microphone; may return nothing).",
    OBJ({"seconds": I("How long to listen (default 6, max 20)")}),
)
def listen(seconds: int = 6) -> dict[str, Any]:
    wait = max(2, min(int(seconds or 6), 20))
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
        "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
        "$r.SetInputToDefaultAudioDevice(); "
        f"$res = $r.Recognize([TimeSpan]::FromSeconds({wait})); "
        "if ($res) { $res.Text } else { '' }"
    )
    ok, detail = _powershell(script, timeout=wait + 15)
    if not ok:
        return {"error": detail}
    heard = (detail or "").strip()
    return {"heard": heard, "empty": heard == "", "seconds": wait}
