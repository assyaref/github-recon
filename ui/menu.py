"""Keyboard-driven menus and the main application loop.

Navigation: ↑/↓ (or W/S, K/J) to move, ENTER to select, type a two-digit code
to jump straight to an item, ESC to go back. Falls back to a numbered prompt
when the terminal is not interactive.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

from rich.console import RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from core.context import AppContext
from core.github_client import GitHubAPIError
from ui import banner as ui_banner
from ui.components import GoBack, console, error, footer, pause, spinner, warn
from ui.dashboard import body as dashboard_body
from ui.dashboard import collect_status, show_dashboard
from utils.logger import get_logger

log = get_logger("menu")

MenuItem = tuple[str, str]  # (code, label)


# ------------------------------------------------------------- key handling
@dataclass
class MenuState:
    codes: list[str]
    index: int = 0
    buffer: str = ""
    selected: str | None = None
    message: str = ""
    extra: dict = field(default_factory=dict)


def apply_key(state: MenuState, key: str, allow_back: bool = True) -> MenuState:
    """Pure state transition for a key press (unit tested)."""
    state.message = ""
    n = len(state.codes)
    if key in ("up", "w", "k"):
        state.index = (state.index - 1) % n
        state.buffer = ""
    elif key in ("down", "s", "j", "tab"):
        state.index = (state.index + 1) % n
        state.buffer = ""
    elif key == "home":
        state.index, state.buffer = 0, ""
    elif key == "end":
        state.index, state.buffer = n - 1, ""
    elif key == "backspace":
        state.buffer = state.buffer[:-1]
    elif key == "esc" or (key == "b" and allow_back):
        state.selected = "__esc__"
    elif key == "enter":
        if state.buffer:
            code = state.buffer.zfill(2)
            if code in state.codes:
                state.selected = code
            else:
                state.message = f"Unknown code {state.buffer}"
            state.buffer = ""
        else:
            state.selected = state.codes[state.index]
    elif key.isdigit() and len(key) == 1:
        state.buffer += key
        if len(state.buffer) >= 2:
            code = state.buffer[-2:]
            state.buffer = ""
            if code in state.codes:
                state.index = state.codes.index(code)
                state.selected = code
            else:
                state.message = f"Unknown code {code}"
        else:
            # highlight the code a lone digit would select with ENTER ("7" -> "07")
            padded = state.buffer.zfill(2)
            if padded in state.codes:
                state.index = state.codes.index(padded)
    return state


def read_key() -> str:
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            return {"H": "up", "P": "down", "G": "home", "O": "end"}.get(msvcrt.getwch(), "")
        if ch == "\x03":
            raise KeyboardInterrupt
        return {"\r": "enter", "\n": "enter", "\x1b": "esc", "\x08": "backspace", "\t": "tab"}.get(ch, ch.lower())
    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        # os.read (unbuffered) so select() sees exactly what is still pending on the fd
        ch = os.read(fd, 1).decode("utf-8", "ignore")
        rest = None
        if ch == "\x1b" and select.select([fd], [], [], ESC_TIMEOUT)[0]:
            # read exactly one escape sequence (e.g. "[A", "[1~") so held-down keys aren't merged
            rest = os.read(fd, 1).decode("utf-8", "ignore")
            while rest[:1] in ("[", "O") and len(rest) < 8 and not (len(rest) > 1 and rest[-1].isalpha()) \
                    and not rest.endswith("~"):
                rest += os.read(fd, 1).decode("utf-8", "ignore")
        return posix_key(ch, rest)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


ESC_TIMEOUT = 0.05  # seconds: arrow keys send their bytes together, a lone ESC sends nothing after it
_ESC_SEQUENCES = {"[A": "up", "[B": "down", "[H": "home", "[F": "end", "[1~": "home", "[4~": "end",
                  "OA": "up", "OB": "down", "OH": "home", "OF": "end"}


def posix_key(ch: str, rest: str | None = None) -> str:
    """Map raw POSIX terminal bytes to a key name. `rest` holds the bytes that followed ESC
    (None = nothing followed, i.e. the ESC key itself). Pure, so it is unit tested."""
    if ch == "\x1b":
        if not rest:
            return "esc"
        return _ESC_SEQUENCES.get(rest, "")  # unknown sequence (F-keys, Alt+x ...) is ignored
    if ch == "\x03":
        raise KeyboardInterrupt
    return {"\r": "enter", "\n": "enter", "\x7f": "backspace", "\x08": "backspace", "\t": "tab"}.get(ch, ch.lower())


def interactive_supported() -> bool:
    return console.is_terminal and sys.stdin.isatty() and not os.environ.get("RECON_SIMPLE_MENU")


def render_menu(items: Sequence[MenuItem], state: MenuState | None, title: str, columns: int) -> Panel:
    grid = Table.grid(expand=True, padding=(0, 3))
    for _ in range(columns):
        grid.add_column(ratio=1)
    cells = []
    for i, (code, label) in enumerate(items):
        active = state is not None and i == state.index
        if active:
            cells.append(Text.assemble((f"[{code}] {label}".ljust(34), "highlight"), (" ▶", "primary"),
                                       no_wrap=True, overflow="ellipsis"))
        else:
            style = "danger" if code == "00" else "value"
            cells.append(Text.assemble((f"[{code}]", "primary"), (f" {label}", style),
                                       no_wrap=True, overflow="ellipsis"))
    rows = (len(cells) + columns - 1) // columns
    for r in range(rows):
        grid.add_row(*[cells[c * rows + r] if c * rows + r < len(cells) else Text("") for c in range(columns)])
    hint = "↑↓ · ENTER · code · ESC"
    if state and state.buffer:
        hint = f"code: {state.buffer}_"
    if state and state.message:
        hint = state.message
    return Panel(grid, title=f"[primary]☰ {title}[/]", title_align="left", border_style="frame",
                 subtitle=f"[muted]{hint}[/]", subtitle_align="right", padding=(0, 1))


Frame = Optional[Callable[[Panel], RenderableType]]


def select_menu(items: Sequence[MenuItem], title: str = "COMMAND MENU", columns: int = 2,
                esc_code: str = "00", frame: Frame = None, allow_back: bool = True) -> str:
    """Arrow-key menu. `frame` wraps the menu panel (e.g. inside the dashboard layout)."""
    codes = [c for c, _ in items]
    wrap = frame or (lambda panel: panel)
    if not interactive_supported():
        console.print(wrap(render_menu(items, None, title, columns)))
        while True:
            try:
                raw = console.input("[primary]ASSYAREF@GITHUB-RECON[/][cyan]:~$[/] ").strip()
            except EOFError:
                return esc_code
            if allow_back and raw.lower() in ("b", "back"):
                return esc_code
            code = raw.zfill(2) if raw.isdigit() else raw
            if code in codes:
                return code
            error("Unknown option.")
    state = MenuState(codes)
    with Live(wrap(render_menu(items, state, title, columns)), console=console, auto_refresh=False,
              transient=True) as live:
        while state.selected is None:
            apply_key(state, read_key(), allow_back)
            live.update(wrap(render_menu(items, state, title, columns)), refresh=True)
    chosen = esc_code if state.selected == "__esc__" else state.selected
    label = dict(items).get(chosen, "")
    console.print(f"[primary]ASSYAREF@GITHUB-RECON[/][cyan]:~$[/] [accent][{chosen}] {label}[/]")
    return chosen


# --------------------------------------------------------------- main loop
MAIN_MENU: list[MenuItem] = [
    ("01", "GLOBAL REPOSITORY SEARCH"),
    ("02", "PUBLIC REPOSITORY SEARCH"),
    ("03", "PRIVATE REPOSITORY SEARCH"),
    ("04", "GITHUB USER INTELLIGENCE"),
    ("05", "ORGANIZATION EXPLORER"),
    ("06", "REPOSITORY INTELLIGENCE"),
    ("07", "SOURCE CODE EXPLORER"),
    ("08", "BRANCH INTELLIGENCE"),
    ("09", "CONTRIBUTOR ANALYSIS"),
    ("10", "REPOSITORY ANALYTICS"),
    ("11", "EXPORT CENTER"),
    ("12", "AUTHENTICATION CENTER"),
    ("13", "API MONITOR"),
    ("14", "SEARCH HISTORY"),
    ("15", "SYSTEM CONFIGURATION"),
    ("00", "EXIT SYSTEM"),
]


def handlers() -> dict[str, Callable[[AppContext], None]]:
    from modules import (analytics, api_monitor, auth_center, branches, code_explorer, contributors,
                         export, global_search, organization, private_search, public_search,
                         repository, search_history, system_config, user_intelligence)
    return {
        "01": global_search.screen,
        "02": public_search.screen,
        "03": private_search.screen,
        "04": user_intelligence.screen,
        "05": organization.screen,
        "06": repository.screen,
        "07": code_explorer.screen,
        "08": branches.screen,
        "09": contributors.screen,
        "10": analytics.screen,
        "11": export.screen,
        "12": auth_center.screen,
        "13": api_monitor.screen,
        "14": search_history.screen,
        "15": system_config.screen,
    }


def run(ctx: AppContext, animated: bool = True) -> None:
    table = handlers()
    ui_banner.boot_sequence(animated and ctx.settings.animations)
    while True:
        console.clear()
        with spinner("Querying uplink status…"):
            status = collect_status(ctx)
        ui_banner.print_banner(status.api_ok)
        show_dashboard(ctx, status)
        code = select_menu(MAIN_MENU, "MAIN MENU", columns=1,
                           frame=lambda panel: dashboard_body(ctx, status, panel), allow_back=False)
        if code == "00":
            footer()
            ui_banner.shutdown_sequence(ctx.settings.animations)
            return
        console.clear()
        try:
            table[code](ctx)
        except GoBack:
            pass  # 'b' at a module's top prompt -> back to the dashboard
        except KeyboardInterrupt:
            warn("Operation aborted by operator.")
            pause()
        except GitHubAPIError as exc:
            error(str(exc))
            pause()
        except Exception as exc:  # keep the terminal alive, log the details
            log.exception("Unhandled error in module %s", code)
            error(f"Unexpected error: {type(exc).__name__}: {exc}")
            pause()
