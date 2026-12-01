"""Command line entry point: ``pc-agent`` (or ``python -m pc_agent``)."""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path
from typing import Any


def _bootstrap(cfg: dict[str, Any]):
    """Import tools, wire runtime + memory. Returns (cfg, mem, tools_module)."""
    from pc_agent import tools  # noqa: F401  (registers every built-in tool)
    from pc_agent.memory import Memory
    from pc_agent.plugins import load_plugins
    from pc_agent.runtime import Runtime, set_runtime

    mem = Memory()
    set_runtime(Runtime(cfg, mem))

    folder = Path(cfg.get("plugins_dir") or (Path.home() / "PC-Agent" / "plugins"))
    loaded = load_plugins(folder)
    if loaded:
        print(f"plugins loaded: {', '.join(loaded)}")
    return cfg, mem, tools


def main(argv: list[str] | None = None) -> int:
    from pc_agent import __version__
    from pc_agent.config import app_dir, load_config, save_config

    parser = argparse.ArgumentParser(
        prog="pc-agent",
        description="Local Gemini-powered desktop assistant with an on-screen bot.",
    )
    parser.add_argument("--version", action="version", version=f"pc-agent {__version__}")
    parser.add_argument("--config", action="store_true", help="print the config file path and exit")
    parser.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"), action="append",
                        help="set a config value, e.g. --set gemini_api_key AIza...")
    parser.add_argument("--tools", action="store_true", help="list every registered tool and exit")
    parser.add_argument("--ask", metavar="TEXT", help="ask one question in the terminal, no window")
    parser.add_argument("--check", action="store_true", help="check the setup and exit")
    args = parser.parse_args(argv)

    cfg = load_config()

    if args.config:
        print(app_dir() / "config.json")
        return 0

    if args.set:
        for key, value in args.set:
            cfg[key] = value
        save_config(cfg)
        print(f"saved to {app_dir() / 'config.json'}")

    if args.tools:
        from pc_agent import tools  # noqa: F401

        from pc_agent.tools.registry import REGISTRY

        for name in sorted(REGISTRY):
            print(f"{name:26s} {'DESTRUCTIVE' if REGISTRY[name].destructive else ''}")
        print(f"\n{len(REGISTRY)} tools")
        return 0

    if args.check:
        return _check(cfg)

    if args.ask:
        cfg, mem, _ = _bootstrap(cfg)
        from pc_agent.agent import Agent

        agent = Agent(cfg, mem, notify=lambda m: print(f"  [{m}]"), confirm=_terminal_confirm)
        try:
            print(agent.ask(args.ask))
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}")
            return 1
        return 0

    # ---- normal GUI start ----
    cfg, mem, _ = _bootstrap(cfg)
    from pc_agent.agent import Agent
    from pc_agent.runtime import set_notifier
    from pc_agent.ui import BotUI

    ui = BotUI(cfg, mem, on_quit=mem.close)

    def _event(kind: str, payload: dict[str, Any]) -> None:
        if kind == "tool_start":
            ui.events.put(("tool", f"-> {payload.get('name')} ..."))
        elif kind == "tool_end":
            mark = "ok" if payload.get("ok") else ("declined" if payload.get("declined") else "failed")
            ui.events.put(("tool", f"{mark}: {payload.get('name')}"))

    agent = Agent(
        cfg,
        mem,
        notify=lambda m: ui.events.put(("status", m)),
        confirm=ui.ask_confirm,
        on_event=_event,
    )
    ui.set_agent(agent)
    set_notifier(lambda msg: ui.events.put(("bot", msg)))

    def _cleanup() -> None:
        try:
            from pc_agent.tools import browser

            browser.browser_close()
        except Exception:  # noqa: BLE001
            pass

    original_quit = ui.quit

    def quit_and_cleanup() -> None:
        _cleanup()
        original_quit()

    ui.quit = quit_and_cleanup  # type: ignore[method-assign]

    if not cfg.get("gemini_api_key"):
        ui.show_chat()  # the setup wizard opens by itself

    ui.run()
    return 0


def _terminal_confirm(prompt: str) -> bool:
    print("\n--- confirmation needed ---")
    print(prompt)
    return input("chalao? [y/N] ").strip().lower() in {"y", "yes", "h", "haan"}


def _check(cfg: dict[str, Any]) -> int:
    from pc_agent import __version__
    from pc_agent.config import app_dir

    print(f"pc-agent {__version__}")
    ok = True

    print(f"  python      : {sys.version.split()[0]}")
    print(f"  config      : {app_dir() / 'config.json'}")
    print(f"  workspace   : {cfg.get('workspace_dir')}")

    print(f"  gemini key  : {'set' if cfg.get('gemini_api_key') else 'MISSING - Settings > Gemini API key'}")
    ok &= bool(cfg.get("gemini_api_key"))

    try:
        import tkinter  # noqa: F401

        print("  tkinter     : ok")
    except ImportError:
        print("  tkinter     : MISSING (Linux: sudo apt install python3-tk)")
        ok = False

    try:
        import playwright  # noqa: F401

        print("  playwright  : ok")
    except ImportError:
        print("  playwright  : MISSING (pip install playwright && playwright install chromium)")
        ok = False

    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401

        print("  tray icon   : ok")
    except ImportError:
        print("  tray icon   : MISSING (pip install pystray Pillow) - bot still works without it")

    try:
        import googleapiclient  # noqa: F401

        print("  google drive: ok")
    except ImportError:
        print("  google drive: not installed (pip install 'pc-agent[drive]') - optional")

    print(f"  github token: {'set' if cfg.get('github_token') else 'not set (optional)'}")
    print(f"  plugins dir : {cfg.get('plugins_dir')}")

    print("\nREADY" if ok else "\nSETUP INCOMPLETE")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        raise SystemExit(1)
