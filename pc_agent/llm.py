"""Minimal Google Gemini client (REST, free tier friendly).

Uses the plain REST endpoint so there is no SDK version to break:
https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent
"""
from __future__ import annotations

import json
from typing import Any

import requests

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"


class GeminiError(RuntimeError):
    pass


class Gemini:
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: int = 180) -> None:
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-2.5-flash").strip()
        self.timeout = timeout

    # ------------------------------------------------------------------
    def generate(
        self,
        contents: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise GeminiError(
                "Gemini API key set kora hoyni. Settings kholo ar nijer free key dao "
                "(aistudio.google.com/apikey theke)."
            )
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 4096},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": tools}]

        url = f"{API_ROOT}/models/{self.model}:generateContent"
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise GeminiError(f"Network problem: {exc}") from exc

        if resp.status_code != 200:
            detail = resp.text[:600]
            raise GeminiError(f"Gemini {resp.status_code}: {detail}")
        return resp.json()

    # ------------------------------------------------------------------
    def ping(self) -> str:
        """Cheap check that the key + model work."""
        data = self.generate([{"role": "user", "parts": [{"text": "Reply with the single word: ok"}]}])
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip() or "(empty reply)"
