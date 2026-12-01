"""Thin wrapper so ``python main.py`` still works after ``pip install``.

Prefer the installed command::

    pc-agent            # start the bot
    python -m pc_agent  # same thing without installing
"""
from __future__ import annotations

import sys
import traceback


def main() -> int:
    from pc_agent.cli import main as cli_main

    return cli_main(sys.argv[1:])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        input("\nError holo. Enter chepe bondho koro...")
        sys.exit(1)
