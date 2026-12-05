"""Tactical Intelligence Terminal theme — ASSYAREF.DEV visual identity."""
from __future__ import annotations

from rich.theme import Theme

TACTICAL_GREEN = "#00ff41"
DEEP_GREEN = "#0f8a2e"
NEON_CYAN = "#00e5ff"
ELECTRIC_BLUE = "#1e90ff"
PURPLE = "#b45cff"
FRAME = "#00a8c6"
AMBER = "#ffd700"
RED = "#ff3b3b"
PINK = "#ff5f87"

THEME = Theme({
    "primary": f"bold {TACTICAL_GREEN}",
    "green": TACTICAL_GREEN,
    "dgreen": DEEP_GREEN,
    "accent": f"bold {NEON_CYAN}",
    "cyan": NEON_CYAN,
    "electric": f"bold {ELECTRIC_BLUE}",
    "blue": ELECTRIC_BLUE,
    "purple": f"bold {PURPLE}",
    "frame": FRAME,
    "label": "#5fd7ff",
    "value": "#d7ffd7",
    "muted": "#5f875f",
    "warn": f"bold {AMBER}",
    "danger": f"bold {RED}",
    "ok": f"bold {TACTICAL_GREEN}",
    "private": f"bold {PINK}",
    "public": f"bold {TACTICAL_GREEN}",
    "highlight": f"bold black on {TACTICAL_GREEN}",
})

# Ordered palette for language distribution bars.
CHART_COLORS = [ELECTRIC_BLUE, AMBER, PURPLE, TACTICAL_GREEN, NEON_CYAN, PINK, "#ff8c00", "#7fffd4"]
