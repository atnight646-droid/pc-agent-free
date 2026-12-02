"""Tool package. Importing this module registers every tool."""
from __future__ import annotations

from .registry import (  # noqa: F401
    ARR,
    B,
    I,
    N,
    OBJ,
    REGISTRY,
    S,
    Tool,
    declarations,
    names,
    tool,
)

# Importing the modules runs the @tool decorators.
from . import files  # noqa: E402,F401
from . import apps  # noqa: E402,F401
from . import browser  # noqa: E402,F401
from . import code  # noqa: E402,F401
from . import github  # noqa: E402,F401
from . import drive  # noqa: E402,F401
from . import extra  # noqa: E402,F401
from . import readers  # noqa: E402,F401
from . import pdfout  # noqa: E402,F401
from . import desktop  # noqa: E402,F401
from . import memtools  # noqa: E402,F401
from . import planner  # noqa: E402,F401
from . import history  # noqa: E402,F401
from . import knowledge  # noqa: E402,F401
from . import bridge  # noqa: E402,F401
from . import diag  # noqa: E402,F401
from . import sandbox  # noqa: E402,F401
from . import learning  # noqa: E402,F401
from . import team  # noqa: E402,F401
from . import speech  # noqa: E402,F401
from . import schedule  # noqa: E402,F401

__all__ = ["REGISTRY", "declarations", "names", "tool", "S", "I", "N", "B", "ARR", "OBJ", "Tool"]
