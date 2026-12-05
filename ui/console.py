"""The single shared Rich console."""
from __future__ import annotations

import sys

from rich.console import Console

from config.theme import THEME

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (ValueError, OSError):
        pass

console = Console(theme=THEME, highlight=False)
