"""Entry point: python main.py"""
from __future__ import annotations

import sys
import traceback


def main() -> int:
    from pc_agent import tools  # noqa: F401  (registers every tool)
    from pc_agent.agent import Agent
    from pc_agent.config import load_config
    from pc_agent.memory import Memory
    from pc_agent.runtime import Runtime, set_runtime
    from pc_agent.ui import BotUI

    cfg = load_config()
    mem = Memory()
    set_runtime(Runtime(cfg, mem))

    ui = BotUI(cfg, mem, on_quit=mem.close)
    agent = Agent(cfg, mem, notify=lambda m: ui.events.put(("status", m)), confirm=ui.ask_confirm)
    ui.set_agent(agent)

    # Close the controlled Chrome when the app exits.
    def _cleanup() -> None:
        try:
            from pc_agent.tools import browser

            browser.browser_close()
        except Exception:  # noqa: BLE001
            pass

    orig_quit = ui.quit

    def quit_and_cleanup() -> None:
        _cleanup()
        orig_quit()

    ui.quit = quit_and_cleanup  # type: ignore[method-assign]

    if not cfg.get("gemini_api_key"):
        ui.show_chat()
        ui.open_settings()

    ui.run()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        input("\nError holo. Enter chepe bondho koro...")
        sys.exit(1)
