"""LLM providers: Ollama (local, no key) and Gemini (cloud), one interface.

The rest of the app talks in a neutral message format, so switching provider
never touches the agent or the tools::

    {"role": "user",      "text": "...", "images": [{"mime": ..., "b64": ...}]}
    {"role": "assistant", "text": "...", "tool_calls": [{"name": ..., "args": {...}}]}
    {"role": "tool",      "text": "<json result>", "tool_name": "..."}

Every provider call is wrapped in retries + fallback, so a dead Ollama, a missing
model, a rate-limited key or a dropped connection never crashes the app.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import time
from pathlib import Path
from typing import Any

import requests

GEMINI_ROOT = "https://generativelanguage.googleapis.com/v1beta"
FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest", "gemini-2.5-pro")
_RETRY_STATUS = {429, 500, 502, 503, 504}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


class LLMError(RuntimeError):
    pass


# --------------------------------------------------------------- helpers
def image_part(path: str | Path) -> dict[str, str]:
    """Turn an image file into ``{"mime", "b64"}`` for a message."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"image nei: {p}")
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    if mime not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        mime = "image/png"
    return {"mime": mime, "b64": base64.b64encode(p.read_bytes()).decode("ascii")}


def _lower_types(schema: Any) -> Any:
    """Gemini-style schema (OBJECT/STRING) -> OpenAI-style (object/string)."""
    if isinstance(schema, dict):
        out = {}
        for key, value in schema.items():
            if key == "type" and isinstance(value, str):
                out[key] = value.lower()
            else:
                out[key] = _lower_types(value)
        return out
    if isinstance(schema, list):
        return [_lower_types(v) for v in schema]
    return schema


def to_openai_tools(declarations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tools = []
    for decl in declarations:
        fn = {"name": decl["name"], "description": decl.get("description", "")}
        if decl.get("parameters", {}).get("properties"):
            fn["parameters"] = _lower_types(decl["parameters"])
        else:
            fn["parameters"] = {"type": "object", "properties": {}}
        tools.append({"type": "function", "function": fn})
    return tools


# ------------------------------------------------------------- providers
class BaseClient:
    name = "base"
    supports_vision = True

    def available(self) -> tuple[bool, str]:
        return False, "not configured"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
    ) -> dict[str, Any]:
        raise NotImplementedError


class GeminiClient(BaseClient):
    name = "gemini"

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
        self.on_retry = on_retry or (lambda _m: None)

    def available(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "Gemini API key nei (Settings > Gemini API key)"
        return True, f"gemini/{self.model}"

    def _models(self) -> list[str]:
        chain = [self.model]
        for m in self.fallback_models:
            if m not in chain:
                chain.append(m)
        return chain

    # -- conversion ----------------------------------------------------
    @staticmethod
    def _convert(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role")
            if role == "tool":
                part = {
                    "functionResponse": {
                        "name": msg.get("tool_name") or "tool",
                        "response": {"result": msg.get("text", "")},
                    }
                }
                # group consecutive tool results into one user turn
                if out and out[-1]["role"] == "user" and "functionResponse" in out[-1]["parts"][0]:
                    out[-1]["parts"].append(part)
                else:
                    out.append({"role": "user", "parts": [part]})
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.get("text"):
                    parts.append({"text": msg["text"]})
                for call in msg.get("tool_calls", []):
                    parts.append({"functionCall": {"name": call["name"], "args": call.get("args") or {}}})
                out.append({"role": "model", "parts": parts or [{"text": ""}]})
            else:
                parts = [{"text": msg.get("text", "")}]
                for img in msg.get("images", []):
                    parts.append({"inlineData": {"mimeType": img["mime"], "data": img["b64"]}})
                if out and out[-1]["role"] == "user" and "functionResponse" not in out[-1]["parts"][0]:
                    out[-1]["parts"].extend(parts)
                else:
                    out.append({"role": "user", "parts": parts})
        return out

    # -- call ----------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
    ) -> dict[str, Any]:
        ok, why = self.available()
        if not ok:
            raise LLMError(why)

        payload: dict[str, Any] = {
            "contents": self._convert(messages),
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 4096},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": tools}]

        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

        last = ""
        for model in self._models():
            url = f"{GEMINI_ROOT}/models/{model}:generateContent"
            for attempt in range(self.max_retries):
                try:
                    resp = requests.post(url, headers=headers, data=body, timeout=self.timeout)
                except requests.RequestException as exc:
                    last = f"network: {exc}"
                    time.sleep(1.5 * (attempt + 1))
                    continue

                if resp.status_code == 200:
                    return self._normalise(resp.json(), model)

                last = f"{resp.status_code} {resp.text[:400]}"
                if resp.status_code == 404:
                    break
                if resp.status_code in _RETRY_STATUS:
                    wait = 2 ** attempt
                    self.on_retry(f"gemini {model}: {resp.status_code}, {wait}s porে abar")
                    time.sleep(wait)
                    continue
                if resp.status_code in (400, 403):
                    raise LLMError(f"Gemini {resp.status_code}: {resp.text[:300]}")
                raise LLMError(f"Gemini {resp.status_code}: {resp.text[:300]}")

        raise LLMError(f"Gemini fail: {last}")

    def _normalise(self, data: dict[str, Any], model: str) -> dict[str, Any]:
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"Gemini er uttor bujhlam na: {json.dumps(data)[:300]}")
        text = "".join(p.get("text", "") for p in parts if p.get("text"))
        calls = [
            {"name": p["functionCall"].get("name"), "args": p["functionCall"].get("args") or {}}
            for p in parts
            if "functionCall" in p
        ]
        return {"text": text, "tool_calls": calls, "provider": "gemini", "model": model}


class OllamaClient(BaseClient):
    name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:7b",
        timeout: int = 300,
        max_retries: int = 2,
        on_retry: Any = None,
    ) -> None:
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = (model or "qwen2.5:7b").strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.on_retry = on_retry or (lambda _m: None)
        self._cache: tuple[float, list[str]] = (0.0, [])

    # -- discovery -----------------------------------------------------
    def models(self, ttl: float = 20.0) -> list[str]:
        stamp, cached = self._cache
        if time.time() - stamp < ttl and cached:
            return cached
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=4)
            resp.raise_for_status()
            names = [m.get("name", "") for m in resp.json().get("models", [])]
        except requests.RequestException:
            names = []
        self._cache = (time.time(), names)
        return names

    def available(self) -> tuple[bool, str]:
        names = self.models()
        if not names:
            return False, f"Ollama cholche na ({self.base_url}). 'ollama serve' chalao."
        if self.model not in names and not any(n.startswith(self.model.split(":")[0]) for n in names):
            return False, f"Ollama model '{self.model}' nei. Chalao: ollama pull {self.model}"
        return True, f"ollama/{self.model}"

    # -- conversion ----------------------------------------------------
    @staticmethod
    def _convert(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role")
            if role == "tool":
                out.append({"role": "tool", "content": str(msg.get("text", "")),
                            "tool_name": msg.get("tool_name") or "tool"})
            elif role == "assistant":
                item: dict[str, Any] = {"role": "assistant", "content": msg.get("text", "")}
                calls = msg.get("tool_calls") or []
                if calls:
                    item["tool_calls"] = [
                        {"function": {"name": c["name"], "arguments": c.get("args") or {}}} for c in calls
                    ]
                out.append(item)
            else:
                item = {"role": "user", "content": msg.get("text", "")}
                images = [img["b64"] for img in msg.get("images", [])]
                if images:
                    item["images"] = images
                out.append(item)
        return out

    # -- call ----------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._convert(messages),
            "stream": False,
            "options": {"temperature": temperature},
        }
        if system:
            payload["messages"].insert(0, {"role": "system", "content": system})
        if tools:
            payload["tools"] = to_openai_tools(tools)

        last = ""
        for attempt in range(self.max_retries):
            try:
                resp = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
            except requests.ConnectionError:
                raise LLMError(
                    f"Ollama e connect korte parlam na ({self.base_url}). "
                    "Ollama install koro (ollama.com) ar chalao: ollama serve"
                )
            except requests.RequestException as exc:
                last = f"network: {exc}"
                time.sleep(1.5 * (attempt + 1))
                continue

            if resp.status_code == 404:
                raise LLMError(f"Ollama model '{self.model}' nei. Chalao: ollama pull {self.model}")
            if resp.status_code >= 400:
                last = f"{resp.status_code} {resp.text[:300]}"
                if resp.status_code in _RETRY_STATUS:
                    time.sleep(2 ** attempt)
                    continue
                raise LLMError(f"Ollama {resp.status_code}: {resp.text[:300]}")

            return self._normalise(resp.json())

        raise LLMError(f"Ollama fail: {last}")

    def _normalise(self, data: dict[str, Any]) -> dict[str, Any]:
        msg = data.get("message") or {}
        text = msg.get("content") or ""
        calls: list[dict[str, Any]] = []
        for call in msg.get("tool_calls") or []:
            fn = call.get("function") or {}
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append({"name": fn.get("name"), "args": args or {}})
        return {"text": text, "tool_calls": calls, "provider": "ollama", "model": self.model}


# ------------------------------------------------------------------ LLM
class LLM:
    """Provider chooser: tries the preferred one, then the other."""

    def __init__(self, cfg: dict[str, Any], on_retry: Any = None) -> None:
        self.cfg = cfg
        self.on_retry = on_retry or (lambda _m: None)
        self.gemini = GeminiClient(
            cfg.get("gemini_api_key", ""),
            cfg.get("gemini_model") or "gemini-2.5-flash",
            on_retry=self.on_retry,
        )
        self.ollama = OllamaClient(
            cfg.get("ollama_url") or "http://localhost:11434",
            cfg.get("ollama_model") or "qwen2.5:7b",
            on_retry=self.on_retry,
        )
        self.last_provider = ""

    def reconfigure(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.gemini = GeminiClient(cfg.get("gemini_api_key", ""),
                                   cfg.get("gemini_model") or "gemini-2.5-flash",
                                   on_retry=self.on_retry)
        self.ollama = OllamaClient(cfg.get("ollama_url") or "http://localhost:11434",
                                   cfg.get("ollama_model") or "qwen2.5:7b",
                                   on_retry=self.on_retry)

    def order(self) -> list[BaseClient]:
        choice = (self.cfg.get("llm_provider") or "auto").lower()
        if choice == "ollama":
            return [self.ollama, self.gemini]
        if choice == "gemini":
            return [self.gemini, self.ollama]
        # auto: prefer the local model when it is actually running
        if self.ollama.available()[0]:
            return [self.ollama, self.gemini]
        return [self.gemini, self.ollama]

    def status(self) -> dict[str, Any]:
        g_ok, g_why = self.gemini.available()
        o_ok, o_why = self.ollama.available()
        return {
            "provider_setting": self.cfg.get("llm_provider") or "auto",
            "gemini": {"ready": g_ok, "detail": g_why},
            "ollama": {"ready": o_ok, "detail": o_why, "models": self.ollama.models()[:8]},
            "active_order": [c.name for c in self.order()],
        }

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
        vision: bool = False,
    ) -> dict[str, Any]:
        errors: list[str] = []
        for client in self.order():
            ok, why = client.available()
            if not ok:
                errors.append(f"{client.name}: {why}")
                continue
            if vision and not client.supports_vision:
                errors.append(f"{client.name}: vision nei")
                continue
            try:
                reply = client.chat(messages, tools=tools, system=system, temperature=temperature)
            except LLMError as exc:
                errors.append(f"{client.name}: {exc}")
                self.on_retry(f"{client.name} fail - porer provider chesta korchi")
                continue
            self.last_provider = reply.get("provider", client.name)
            return reply

        raise LLMError("Kono model uttor dite parlo na:\n" + "\n".join(f"- {e}" for e in errors))

    def ping(self) -> str:
        reply = self.chat([{"role": "user", "text": "Reply with the single word: ok"}])
        return (reply.get("text") or "").strip() or "(empty reply)"
