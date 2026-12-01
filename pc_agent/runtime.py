"""Small runtime holder so tool modules can reach config + memory."""
from __future__ import annotations

from typing import Any


class Runtime:
    def __init__(self, cfg: dict[str, Any], memory: Any) -> None:
        self.cfg = cfg
        self.memory = memory


_runtime: Runtime | None = None


def set_runtime(rt: Runtime) -> None:
    global _runtime
    _runtime = rt


def get_runtime() -> Runtime:
    if _runtime is None:
        raise RuntimeError("runtime is not initialised yet")
    return _runtime


def cfg() -> dict[str, Any]:
    return get_runtime().cfg


def memory() -> Any:
    return get_runtime().memory
