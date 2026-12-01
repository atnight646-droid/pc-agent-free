"""``python -m pc_agent`` runs the same entry point as the ``pc-agent`` command."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
