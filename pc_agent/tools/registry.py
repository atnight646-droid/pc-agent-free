"""Tool registry: decorator based, Gemini function-declaration ready."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


# --- tiny schema helpers (Gemini "Schema" objects) ----------------------
def S(desc: str, enum: list[str] | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {"type": "STRING", "description": desc}
    if enum:
        d["enum"] = enum
    return d


def I(desc: str) -> dict[str, Any]:
    return {"type": "INTEGER", "description": desc}


def N(desc: str) -> dict[str, Any]:
    return {"type": "NUMBER", "description": desc}


def B(desc: str) -> dict[str, Any]:
    return {"type": "BOOLEAN", "description": desc}


def ARR(desc: str, items: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"type": "ARRAY", "description": desc, "items": items or {"type": "STRING"}}


def OBJ(
    props: dict[str, Any] | None = None,
    required: list[str] | None = None,
    desc: str | None = None,
) -> dict[str, Any]:
    d: dict[str, Any] = {"type": "OBJECT", "properties": props or {}}
    if required:
        d["required"] = required
    if desc:
        d["description"] = desc
    return d


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]
    destructive: bool = False


REGISTRY: dict[str, Tool] = {}


def tool(
    name: str,
    description: str,
    parameters: dict[str, Any],
    destructive: bool = False,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        REGISTRY[name] = Tool(name, description, parameters, fn, destructive)
        return fn

    return deco


def declarations() -> list[dict[str, Any]]:
    """Gemini ``functionDeclarations`` for every registered tool.

    Tools without arguments omit ``parameters`` entirely, which the API likes
    better than an OBJECT schema with empty properties.
    """
    out: list[dict[str, Any]] = []
    for t in REGISTRY.values():
        decl: dict[str, Any] = {"name": t.name, "description": t.description}
        if t.parameters.get("properties"):
            decl["parameters"] = t.parameters
        out.append(decl)
    return out


def names() -> list[str]:
    return sorted(REGISTRY)
