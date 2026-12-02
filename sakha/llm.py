"""LLM providers: Ollama (local) and Gemini (cloud), one fast interface.

Speed and survival, in one place:
  * one pooled HTTP session per provider (no TLS handshake per call)
  * streaming: text reaches the window while the model is still writing
  * a circuit breaker: a provider that keeps failing is skipped for a while,
    so the next answer does not wait for the same timeout again
  * fast model routing: a short question goes to the lite model
  * retries with backoff + jitter, then automatic failover to the other engine

Neutral message format (the rest of the app only knows this)::

    {"role": "user",      "text": "...", "images": [{"mime": ..., "b64": ...}]}
    {"role": "assistant", "text": "...", "tool_calls": [{"name": ..., "args": {...}}]}
    {"role": "tool",      "text": "<json>", "tool_name": "..."}
"""
from __future__ import annotations

import base64
import json
import mimetypes
import random
import threading
import time
from pathlib import Path
from typing import Any, Callable

import requests

GEMINI_ROOT = "https://generativelanguage.googleapis.com/v1beta"
FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest", "gemini-2.5-pro")
_RETRY_STATUS = {429, 500, 502, 503, 504}
BREAKER_FAILS = 3
BREAKER_SECONDS = 60.0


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
        return {
            key: (value.lower() if key == "type" and isinstance(value, str) else _lower_types(value))
            for key, value in schema.items()
        }
    if isinstance(schema, list):
        return [_lower_types(v) for v in schema]
    return schema


def to_openai_tools(declarations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tools = []
    for decl in declarations:
        fn = {"name": decl["name"], "description": decl.get("description", "")}
        params = decl.get("parameters", {})
        fn["parameters"] = _lower_types(params) if params.get("properties") else {
            "type": "object", "properties": {}
        }
        tools.append({"type": "function", "function": fn})
    return tools


def _session() -> requests.Session:
    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=8, max_retries=0)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class _Breaker:
    """Skip a provider that keeps failing instead of waiting for it again."""

    def __init__(self) -> None:
        self.fails = 0
        self.open_until = 0.0
        self._lock = threading.Lock()

    def is_open(self) -> bool:
        with self._lock:
            return time.time() < self.open_until

    def success(self) -> None:
        with self._lock:
            self.fails = 0
            self.open_until = 0.0

    def failure(self) -> None:
        with self._lock:
            self.fails += 1
            if self.fails >= BREAKER_FAILS:
                self.open_until = time.time() + BREAKER_SECONDS
                self.fails = 0


# ------------------------------------------------------------- providers
class BaseClient:
    name = "base"
    supports_vision = True
    supports_stream = True

    def __init__(self, on_retry: Callable[[str], None] | None = None) -> None:
        self.on_retry = on_retry or (lambda _m: None)
        self.breaker = _Breaker()
        self.http = _session()

    def available(self) -> tuple[bool, str]:
        return False, "not configured"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
        fast: bool = False,
        on_text: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(8.0, (2 ** attempt) * (0.6 + random.random() * 0.8))


class GeminiClient(BaseClient):
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout: int = 120,
        max_retries: int = 2,
        fallback_models: tuple[str, ...] | list[str] = FALLBACK_MODELS,
        fast_model: str = "gemini-2.5-flash-lite",
        on_retry: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(on_retry)
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-2.5-flash").strip()
        self.fast_model = (fast_model or self.model).strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.fallback_models = list(fallback_models)

    def available(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "Gemini API key nei (Settings > Gemini API key)"
        return True, f"gemini/{self.model}"

    def _models(self, fast: bool = False) -> list[str]:
        chain = [self.fast_model if fast else self.model]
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
                part = {"functionResponse": {
                    "name": msg.get("tool_name") or "tool",
                    "response": {"result": msg.get("text", "")},
                }}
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

    def _payload(self, messages, tools, system, temperature) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "contents": self._convert(messages),
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 4096},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": tools}]
        return payload

    # -- call ----------------------------------------------------------
    def chat(self, messages, tools=None, system=None, temperature=0.4, fast=False, on_text=None):
        ok, why = self.available()
        if not ok:
            raise LLMError(why)

        body = json.dumps(self._payload(messages, tools, system, temperature), ensure_ascii=False)
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        last = ""

        for model in self._models(fast):
            for attempt in range(self.max_retries):
                try:
                    if on_text:
                        reply = self._stream(model, body, headers, on_text)
                    else:
                        url = f"{GEMINI_ROOT}/models/{model}:generateContent"
                        resp = self.http.post(url, headers=headers, data=body.encode("utf-8"),
                                              timeout=self.timeout)
                        if resp.status_code == 200:
                            self.breaker.success()
                            return self._normalise(resp.json(), model)
                        reply = None
                        last = f"{resp.status_code} {resp.text[:300]}"
                        if resp.status_code == 404:
                            break
                        if resp.status_code in _RETRY_STATUS:
                            wait = self._backoff(attempt)
                            self.on_retry(f"gemini {model}: {resp.status_code}, {wait:.1f}s porে abar")
                            time.sleep(wait)
                            continue
                        raise LLMError(f"Gemini {resp.status_code}: {resp.text[:300]}")
                    if reply is not None:
                        self.breaker.success()
                        return reply
                except requests.RequestException as exc:
                    last = f"network: {exc}"
                    time.sleep(self._backoff(attempt))
                    continue

        self.breaker.failure()
        raise LLMError(f"Gemini fail: {last}")

    def _stream(self, model: str, body: str, headers: dict[str, str],
                on_text: Callable[[str], None]) -> dict[str, Any] | None:
        url = f"{GEMINI_ROOT}/models/{model}:streamGenerateContent?alt=sse"
        text_parts: list[str] = []
        calls: list[dict[str, Any]] = []
        with self.http.post(url, headers=headers, data=body.encode("utf-8"),
                            timeout=self.timeout, stream=True) as resp:
            if resp.status_code != 200:
                return None
            for raw in resp.iter_lines(decode_unicode=True):
                if not raw or not raw.startswith("data:"):
                    continue
                chunk = raw[5:].strip()
                if chunk in ("", "[DONE]"):
                    continue
                try:
                    data = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                for candidate in data.get("candidates", []):
                    for part in candidate.get("content", {}).get("parts", []):
                        if part.get("text"):
                            text_parts.append(part["text"])
                            on_text(part["text"])
                        if "functionCall" in part:
                            calls.append({
                                "name": part["functionCall"].get("name"),
                                "args": part["functionCall"].get("args") or {},
                            })
        return {"text": "".join(text_parts), "tool_calls": calls,
                "provider": "gemini", "model": model, "streamed": True}

    def _normalise(self, data: dict[str, Any], model: str) -> dict[str, Any]:
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"Gemini er uttor bujhlam na: {json.dumps(data)[:300]}")
        text = "".join(p.get("text", "") for p in parts if p.get("text"))
        calls = [
            {"name": p["functionCall"].get("name"), "args": p["functionCall"].get("args") or {}}
            for p in parts if "functionCall" in p
        ]
        return {"text": text, "tool_calls": calls, "provider": "gemini", "model": model}


class OllamaClient(BaseClient):
    name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2:3b",
        timeout: int = 180,
        max_retries: int = 2,
        on_retry: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(on_retry)
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = (model or "llama3.2:3b").strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self._cache: tuple[float, list[str]] = (0.0, [])

    # -- discovery -----------------------------------------------------
    def models(self, ttl: float = 30.0) -> list[str]:
        stamp, cached = self._cache
        if time.time() - stamp < ttl and cached:
            return cached
        try:
            resp = self.http.get(f"{self.base_url}/api/tags", timeout=3)
            resp.raise_for_status()
            names = [m.get("name", "") for m in resp.json().get("models", [])]
        except requests.RequestException:
            names = []
        self._cache = (time.time(), names)
        return names

    def available(self) -> tuple[bool, str]:
        names = self.models()
        if not names:
            return False, f"Ollama cholche na ({self.base_url})"
        base = self.model.split(":")[0]
        if self.model not in names and not any(n.startswith(base) for n in names):
            return False, f"model '{self.model}' nei (ollama pull {self.model})"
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
    def chat(self, messages, tools=None, system=None, temperature=0.4, fast=False, on_text=None):
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._convert(messages),
            "stream": bool(on_text),
            "options": {"temperature": temperature, "num_predict": 2048},
        }
        if system:
            payload["messages"].insert(0, {"role": "system", "content": system})
        if tools:
            payload["tools"] = to_openai_tools(tools)

        last = ""
        for attempt in range(self.max_retries):
            try:
                if on_text:
                    reply = self._stream(payload, on_text)
                    if reply is not None:
                        self.breaker.success()
                        return reply
                else:
                    resp = self.http.post(f"{self.base_url}/api/chat", json=payload,
                                          timeout=self.timeout)
                    if resp.status_code == 404:
                        raise LLMError(f"Ollama model '{self.model}' nei. ollama pull {self.model}")
                    if resp.status_code >= 400:
                        last = f"{resp.status_code} {resp.text[:200]}"
                        if resp.status_code in _RETRY_STATUS:
                            time.sleep(self._backoff(attempt))
                            continue
                        raise LLMError(f"Ollama {resp.status_code}: {resp.text[:200]}")
                    self.breaker.success()
                    return self._normalise(resp.json())
            except requests.ConnectionError:
                self.breaker.failure()
                raise LLMError(f"Ollama e connect korte parlam na ({self.base_url})")
            except requests.RequestException as exc:
                last = f"network: {exc}"
                time.sleep(self._backoff(attempt))

        self.breaker.failure()
        raise LLMError(f"Ollama fail: {last}")

    def _stream(self, payload: dict[str, Any], on_text: Callable[[str], None]) -> dict[str, Any] | None:
        text_parts: list[str] = []
        calls: list[dict[str, Any]] = []
        with self.http.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout,
                            stream=True) as resp:
            if resp.status_code != 200:
                return None
            for raw in resp.iter_lines(decode_unicode=True):
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                message = data.get("message") or {}
                if message.get("content"):
                    text_parts.append(message["content"])
                    on_text(message["content"])
                for call in message.get("tool_calls") or []:
                    fn = call.get("function") or {}
                    args = fn.get("arguments")
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    calls.append({"name": fn.get("name"), "args": args or {}})
                if data.get("done"):
                    break
        return {"text": "".join(text_parts), "tool_calls": calls,
                "provider": "ollama", "model": self.model, "streamed": True}

    def _normalise(self, data: dict[str, Any]) -> dict[str, Any]:
        msg = data.get("message") or {}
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
        return {"text": msg.get("content") or "", "tool_calls": calls,
                "provider": "ollama", "model": self.model}


# ------------------------------------------------------------------ LLM

#: ready-made endpoints for any OpenAI-compatible API
PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "openai": {"base": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
    "groq": {"base": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile"},
    "openrouter": {"base": "https://openrouter.ai/api/v1", "model": "google/gemini-2.0-flash-001"},
    "deepseek": {"base": "https://api.deepseek.com/v1", "model": "deepseek-chat"},
    "together": {"base": "https://api.together.xyz/v1", "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo"},
    "mistral": {"base": "https://api.mistral.ai/v1", "model": "mistral-small-latest"},
    "lmstudio": {"base": "http://localhost:1234/v1", "model": "local-model"},
    "custom": {"base": "", "model": ""},
}


class OpenAICompatClient(BaseClient):
    """Any server that speaks the OpenAI ``/chat/completions`` API.

    That covers OpenAI, Groq, OpenRouter, DeepSeek, Together, Mistral, LM Studio,
    vLLM, llama.cpp's server and anything else that copied the same shape - so the
    user can bring whatever key they already have.
    """

    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        model: str = "",
        timeout: int = 120,
        max_retries: int = 2,
        on_retry: Callable[[str], None] | None = None,
        label: str = "",
    ) -> None:
        super().__init__(on_retry)
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.label = label or self.base_url or "openai"

    def available(self) -> tuple[bool, str]:
        if not self.base_url:
            return False, "base URL nei (Settings > Any API)"
        if not self.model:
            return False, "model name nei (Settings > Any API)"
        local = "localhost" in self.base_url or "127.0.0.1" in self.base_url
        if not self.api_key and not local:
            return False, "API key nei (Settings > Any API)"
        return True, f"{self.label}/{self.model}"

    @staticmethod
    def _convert(messages: list[dict[str, Any]], system: str | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if system:
            out.append({"role": "system", "content": system})
        pending: list[str] = []
        counter = 0
        for msg in messages:
            role = msg.get("role")
            if role == "tool":
                call_id = pending.pop(0) if pending else "call_0"
                out.append({"role": "tool", "tool_call_id": call_id,
                            "content": str(msg.get("text", ""))})
            elif role == "assistant":
                calls = msg.get("tool_calls") or []
                item: dict[str, Any] = {"role": "assistant", "content": msg.get("text") or ""}
                if calls:
                    ids: list[str] = []
                    item["tool_calls"] = []
                    for call in calls:
                        counter += 1
                        call_id = f"call_{counter}"
                        ids.append(call_id)
                        item["tool_calls"].append({
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": json.dumps(call.get("args") or {}, ensure_ascii=False),
                            },
                        })
                    pending = ids
                out.append(item)
            else:
                images = msg.get("images") or []
                if images:
                    parts: list[dict[str, Any]] = [{"type": "text", "text": msg.get("text", "")}]
                    for img in images:
                        parts.append({"type": "image_url", "image_url": {
                            "url": f"data:{img['mime']};base64,{img['b64']}"}})
                    out.append({"role": "user", "content": parts})
                else:
                    out.append({"role": "user", "content": msg.get("text", "")})
        return out

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if "openrouter" in self.base_url:
            headers["HTTP-Referer"] = "https://github.com/atnight646-droid/pc-agent-free"
            headers["X-Title"] = "Sakha"
        return headers

    def chat(self, messages, tools=None, system=None, temperature=0.4, fast=False, on_text=None):
        ok, why = self.available()
        if not ok:
            raise LLMError(why)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._convert(messages, system),
            "temperature": temperature,
            "stream": bool(on_text),
        }
        if tools:
            payload["tools"] = to_openai_tools(tools)
            payload["tool_choice"] = "auto"

        url = f"{self.base_url}/chat/completions"
        last = ""
        for attempt in range(self.max_retries):
            try:
                if on_text:
                    reply = self._stream(url, payload, on_text)
                    self.breaker.success()
                    return reply
                resp = self.http.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
                if resp.status_code == 200:
                    self.breaker.success()
                    return self._normalise(resp.json())
                last = f"{resp.status_code} {resp.text[:300]}"
                if resp.status_code in _RETRY_STATUS:
                    time.sleep(self._backoff(attempt))
                    continue
                raise LLMError(f"{self.label} {resp.status_code}: {resp.text[:300]}")
            except requests.RequestException as exc:
                last = f"network: {exc}"
                time.sleep(self._backoff(attempt))

        self.breaker.failure()
        raise LLMError(f"{self.label} fail: {last}")

    def _stream(self, url: str, payload: dict[str, Any],
                on_text: Callable[[str], None]) -> dict[str, Any]:
        text_parts: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        with self.http.post(url, headers=self._headers(), json=payload, timeout=self.timeout,
                            stream=True) as resp:
            if resp.status_code != 200:
                raise LLMError(f"{self.label} {resp.status_code}: {resp.text[:200]}")
            for raw in resp.iter_lines(decode_unicode=True):
                if not raw or not raw.startswith("data:"):
                    continue
                chunk = raw[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    data = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                for choice in data.get("choices", []):
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        text_parts.append(delta["content"])
                        on_text(delta["content"])
                    for piece in delta.get("tool_calls") or []:
                        slot = calls.setdefault(piece.get("index", 0), {"name": "", "arguments": ""})
                        fn = piece.get("function") or {}
                        if fn.get("name"):
                            slot["name"] = fn["name"]
                        if fn.get("arguments"):
                            slot["arguments"] += fn["arguments"]
        tool_calls = []
        for index in sorted(calls):
            slot = calls[index]
            try:
                args = json.loads(slot["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            tool_calls.append({"name": slot["name"], "args": args})
        return {"text": "".join(text_parts), "tool_calls": tool_calls,
                "provider": self.label, "model": self.model, "streamed": True}

    def _normalise(self, data: dict[str, Any]) -> dict[str, Any]:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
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
        return {"text": msg.get("content") or "", "tool_calls": calls,
                "provider": self.label, "model": self.model}
class LLM:
    """Provider chooser: preferred first, the other as a fast fallback."""

    def __init__(self, cfg: dict[str, Any], on_retry: Callable[[str], None] | None = None) -> None:
        self.cfg = cfg
        self.on_retry = on_retry or (lambda _m: None)
        self.last_provider = ""
        self._build()

    def _build(self) -> None:
        cfg = self.cfg
        self.gemini = GeminiClient(
            cfg.get("gemini_api_key", ""),
            cfg.get("gemini_model") or "gemini-2.5-flash",
            fast_model=cfg.get("gemini_fast_model") or "gemini-2.5-flash-lite",
            on_retry=self.on_retry,
        )
        self.ollama = OllamaClient(
            cfg.get("ollama_url") or "http://localhost:11434",
            cfg.get("ollama_model") or "llama3.2:3b",
            on_retry=self.on_retry,
        )
        self.openai = OpenAICompatClient(
            cfg.get("openai_base_url") or "",
            cfg.get("openai_api_key") or "",
            cfg.get("openai_model") or "",
            on_retry=self.on_retry,
            label=cfg.get("openai_label") or "openai",
        )

    def reconfigure(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self._build()

    def order(self) -> list[BaseClient]:
        choice = (self.cfg.get("llm_provider") or "auto").lower()
        if choice == "ollama":
            return [self.ollama, self.gemini, self.openai]
        if choice == "gemini":
            return [self.gemini, self.ollama, self.openai]
        if choice in ("openai", "custom", "any", "api"):
            return [self.openai, self.gemini, self.ollama]
        # auto: use whatever is actually ready, local engine first
        if self.ollama.available()[0]:
            return [self.ollama, self.gemini, self.openai]
        if self.gemini.available()[0]:
            return [self.gemini, self.openai, self.ollama]
        return [self.openai, self.gemini, self.ollama]

    def status(self) -> dict[str, Any]:
        g_ok, g_why = self.gemini.available()
        o_ok, o_why = self.ollama.available()
        a_ok, a_why = self.openai.available()
        return {
            "provider_setting": self.cfg.get("llm_provider") or "auto",
            "gemini": {"ready": g_ok, "detail": g_why,
                       "breaker_open": self.gemini.breaker.is_open()},
            "ollama": {"ready": o_ok, "detail": o_why, "models": self.ollama.models()[:8],
                       "breaker_open": self.ollama.breaker.is_open()},
            "openai": {"ready": a_ok, "detail": a_why,
                       "breaker_open": self.openai.breaker.is_open()},
            "active_order": [c.name for c in self.order()],
            "last_provider": self.last_provider,
        }

    @staticmethod
    def _last_user_text(messages: list[dict[str, Any]]) -> str:
        for msg in reversed(messages):
            if msg.get("role") == "user":
                return msg.get("text", "")
        return ""

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        temperature: float = 0.4,
        vision: bool = False,
        on_text: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        errors: list[str] = []
        has_image = any(m.get("images") for m in messages)
        fast = (
            bool(self.cfg.get("fast_mode", True))
            and not vision
            and not has_image
            and len(self._last_user_text(messages)) <= int(self.cfg.get("fast_max_chars") or 400)
        )

        def _open(client: Any) -> bool:
            breaker = getattr(client, "breaker", None)
            return bool(breaker.is_open()) if breaker is not None else False

        candidates = self.order()
        # a provider whose breaker is open goes last instead of first
        candidates.sort(key=_open)

        for client in candidates:
            ok, why = client.available()
            if not ok:
                errors.append(f"{client.name}: {why}")
                continue
            if vision and not client.supports_vision:
                errors.append(f"{client.name}: vision nei")
                continue
            try:
                reply = client.chat(messages, tools=tools, system=system,
                                    temperature=temperature, fast=fast, on_text=on_text)
            except LLMError as exc:
                errors.append(f"{client.name}: {exc}")
                try:
                    from . import usage

                    usage.bump("errors")
                except Exception:  # noqa: BLE001
                    pass
                self.on_retry(f"{client.name} fail - porer engine chesta korchi")
                continue
            self.last_provider = reply.get("provider", client.name)
            try:
                from . import usage

                usage.bump("llm_calls")
                usage.bump("prompt_chars", sum(len(m.get("text") or "") for m in messages))
                usage.bump("reply_chars", len(reply.get("text") or ""))
                usage.bump_provider(self.last_provider)
            except Exception:  # noqa: BLE001
                pass
            return reply

        raise LLMError("Kono engine uttor dite parlo na:\n" + "\n".join(f"- {e}" for e in errors))

    def ping(self) -> str:
        reply = self.chat([{"role": "user", "text": "Reply with the single word: ok"}])
        return (reply.get("text") or "").strip() or "(empty reply)"
