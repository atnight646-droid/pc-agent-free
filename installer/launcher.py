"""Entry point for the packaged Sakha.exe (windowed, no console)."""
from __future__ import annotations

import sys


def main() -> int:
    from sakha.cli import main as cli_main

    return cli_main([])


if __name__ == "__main__":
    sys.exit(main())
