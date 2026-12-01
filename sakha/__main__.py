"""``python -m sakha`` runs the same entry point as the ``sakha`` command."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
