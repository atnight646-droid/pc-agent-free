"""Minimal Google Gemini client (REST, free tier friendly).

Uses the plain REST endpoint so there is no SDK version to break:
https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent

Free-tier reality: you get rate limited (429) and sometimes the model you asked
for is not available for your key (404). So every call retries with backoff and
falls back through a list of models before giving up.
"""
from __future__ import annotations

import json
import time
from typing import Any

import requests

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"

#: tried in order when the configured model is unavailable or rate limited
FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest", "gemini-2.5-pro")

_RETRY_STATUS = {429, 500, 502, 503, 504}


class GeminiError(RuntimeError):
    pass


class Gemini:
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout: int = 180,
        max_retries: int = 3,
        fallback_models: tuple[str, ...] | list[str] = FALLBACK_MODELS,
        on_retry: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-2.5-flash").strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.fallback_models = list(fallback_models)
        self.on_retry = on_retry or (lambda _msg: None)
        self.last_model = ""

    # ------------------------------------------------------------------
    def _models(self) -> list[str]:
        chain = [self.model]
        for m in self.fallback_models:
            if m not in chain:
                chain.append(m)
        return chain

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

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

        last_error = ""
        for model in self._models():
            url = f"{API_ROOT}/models/{model}:generateContent"
            for attempt in range(self.max_retries):
                try:
                    resp = requests.post(url, headers=headers, data=body, timeout=self.timeout)
                except requests.RequestException as exc:
                    last_error = f"network: {exc}"
                    time.sleep(1.5 * (attempt + 1))
                    continue

                if resp.status_code == 200:
                    self.last_model = model
                    return resp.json()

                detail = resp.text[:500]
                last_error = f"{resp.status_code} {detail}"

                if resp.status_code == 404:
                    # model not available for this key - move on
                    break
                if resp.status_code in _RETRY_STATUS:
                    wait = 2 ** attempt
                    self.on_retry(f"{model}: {resp.status_code}, {wait}s pore abar chesta ({attempt + 1}/{self.max_retries})")
                    time.sleep(wait)
                    continue
                if resp.status_code in (400, 403):
                    raise GeminiError(
                        f"Gemini {resp.status_code}: {detail}\n"
                        "Key ta thik ache kina, ar model name ta check koro."
                    )
                raise GeminiError(f"Gemini {resp.status_code}: {detail}")

        raise GeminiError(
            f"Sob model fail holo. Sesh error: {last_error}\n"
            "Free tier e rate limit hote pare - ektu pore abar chesta koro."
        )

    # ------------------------------------------------------------------
    def ping(self) -> str:
        """Cheap check that the key + model work."""
        data = self.generate([{"role": "user", "parts": [{"text": "Reply with the single word: ok"}]}])
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip() or "(empty reply)"
