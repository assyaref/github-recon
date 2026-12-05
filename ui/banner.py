"""ASCII branding: the ASSYAREF.DEV emblem and the GITHUB RECON title block."""
from __future__ import annotations

from rich.align import Align
from rich.box import HEAVY
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from config.settings import APP_NAME, BRAND, DEVELOPER, MOTTO, TAGLINE, VERSION
from ui.animations import boot_sequence, shutdown_sequence  # noqa: F401  (re-export)
from ui.console import console

# "ANSI Shadow" style glyphs; every glyph is 6 rows tall.
GLYPHS: dict[str, list[str]] = {
    "G": [" ██████╗ ", "██╔════╝ ", "██║  ███╗", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "T": ["████████╗", "╚══██╔══╝", "   ██║   ", "   ██║   ", "   ██║   ", "   ╚═╝   "],
    "H": ["██╗  ██╗", "██║  ██║", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"],
    "U": ["██╗   ██╗", "██║   ██║", "██║   ██║", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "B": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██████╔╝", "╚═════╝ "],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "E": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"],
    "C": [" ██████╗", "██╔════╝", "██║     ", "██║     ", "╚██████╗", " ╚═════╝"],
    "O": [" ██████╗ ", "██╔═══██╗", "██║   ██║", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
    " ": ["  "] * 6,
}

# Original ASSYAREF.DEV radar-reticle emblem.
EMBLEM = [
    "   ╭──┬──╮   ",
    " ╭─╯  │  ╰─╮ ",
    " ├────◉────┤ ",
    " ╰─╮  │  ╭─╯ ",
    "   ╰──┴──╯   ",
    "  ⟦ A·DEV ⟧  ",
]
GRADIENT = ["#00ff41", "#00f07a", "#00e0b0", "#00d0e0", "#00bfff", "#1e90ff"]
EMBLEM_WIDTH = 15


def render_word(word: str) -> list[str]:
    rows = [""] * 6
    for ch in word.upper():
        glyph = GLYPHS.get(ch, GLYPHS[" "])
        width = max(len(line) for line in glyph)
        for i in range(6):
            rows[i] += glyph[i].ljust(width)
    return [r.rstrip() for r in rows]


def banner_lines(width: int) -> list[list[str]]:
    """One line of block letters when it fits, otherwise 'GITHUB' over 'RECON'."""
    one_line = render_word(APP_NAME)
    if max(len(r) for r in one_line) + 4 <= width:
        return [one_line]
    return [render_word(w) for w in APP_NAME.split()]


def _title_block(width: int) -> Group:
    parts: list = [Text.assemble((" ".join(BRAND), "primary"))]
    for block in banner_lines(width):
        for i, row in enumerate(block):
            parts.append(Text(row, style=f"bold {GRADIENT[i]}"))
    parts.append(Text(TAGLINE, style="cyan"))
    return Group(*parts)


def _emblem() -> Group:
    return Group(*[Text(line, style="purple" if i == 5 else "accent") for i, line in enumerate(EMBLEM)])


def _info_block(online: bool) -> Table:
    grid = Table.grid(padding=(0, 1))
    grid.add_column(style="label", no_wrap=True)
    grid.add_column(no_wrap=True)
    grid.add_row(Text(MOTTO, style="primary"), "")
    grid.add_row("Version   :", Text(VERSION, style="value"))
    grid.add_row("Developer :", Text(DEVELOPER, style="value"))
    grid.add_row("Status    :", Text("● SYSTEM ONLINE" if online else "● API OFFLINE",
                                     style="ok" if online else "danger"))
    return grid


def banner(online: bool = True) -> Panel:
    width = console.size.width
    info = _info_block(online)
    if width >= 150:
        grid = Table.grid(expand=True, padding=(0, 2))
        grid.add_column(width=EMBLEM_WIDTH, vertical="middle")
        grid.add_column(ratio=1)
        grid.add_column(vertical="middle")
        grid.add_row(_emblem(), _title_block(width - 60), info)
        body = grid
    else:
        if width - EMBLEM_WIDTH - 8 >= 50:  # emblem + stacked block letters
            grid = Table.grid(padding=(0, 2))
            grid.add_column(width=EMBLEM_WIDTH, vertical="middle")
            grid.add_column()
            grid.add_row(_emblem(), _title_block(width - EMBLEM_WIDTH - 8))
        elif width >= 54:  # stacked block letters only
            grid = _title_block(width - 6)
        else:  # very narrow: plain text title
            grid = Group(Text(" ".join(BRAND), style="primary"), Text(APP_NAME, style="bold #00ff41"),
                         Text(TAGLINE, style="cyan"))
        strip = Text.assemble((MOTTO, "primary"), ("  │  ", "muted"), ("v", "label"), (VERSION, "value"),
                              ("  │  ", "muted"),
                              ("● SYSTEM ONLINE" if online else "● API OFFLINE", "ok" if online else "danger"),
                              no_wrap=True, overflow="ellipsis")
        body = Group(Align.center(grid), Align.center(strip))
    return Panel(body, border_style="frame", box=HEAVY, padding=(0, 1),
                 title=f"[primary]{BRAND}[/] [muted]|[/] [cyan]{APP_NAME} v{VERSION}[/]", title_align="left",
                 subtitle=f"[muted]Developer:[/] [primary]{DEVELOPER}[/]", subtitle_align="right")


def print_banner(online: bool = True) -> None:
    console.print(banner(online))
