"""Drop-in plugins: extra tools without touching the source tree.

A plugin is a ``.py`` file in the plugins folder (default
``~/PC-Agent/plugins``, change it with the ``plugins_dir`` config key).
It imports ``tool`` from :mod:`pc_agent.tools.registry`, decorates a normal
Python function, and that function becomes a tool the agent can call.

Example plugin (``hello_tool.py``)::

    from pc_agent.tools.registry import S, tool

    @tool(
        "say_hello",
        "Say hello to someone on this PC.",
        {"type": "OBJECT",
         "properties": {"name": S("Who to greet")},
         "required": ["name"]},
    )
    def say_hello(name: str):
        return {"message": f"Hello {name}!"}

Broken plugins never stop the app: the error is collected and shown.
"""
from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

from .tools.registry import REGISTRY


def load_plugins(folder: Path | str) -> list[str]:
    """Import every ``*.py`` in *folder*. Returns the names that loaded."""
    path = Path(folder).expanduser()
    if not path.is_dir():
        return []

    loaded: list[str] = []
    for file in sorted(path.glob("*.py")):
        if file.name.startswith("_"):
            continue
        before = set(REGISTRY)
        mod_name = f"pc_agent_plugin_{file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, file)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
        except Exception:  # noqa: BLE001
            print(f"[plugin] {file.name} load hoyni:\n{traceback.format_exc(limit=2)}", file=sys.stderr)
            continue
        added = set(REGISTRY) - before
        if added:
            loaded.extend(sorted(added))
        else:
            loaded.append(f"{file.stem} (no new tool)")
    return loaded
