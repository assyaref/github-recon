"""Prompts and terminal messages, plus a single import point for the UI toolkit.

Widgets live in ui.panels / ui.tables / ui.animations; they are re-exported here
so modules can simply `from ui.components import ...`.
"""
from __future__ import annotations

from typing import Callable, Sequence

from rich.markup import escape
from rich.prompt import Confirm, Prompt

from config.theme import THEME  # noqa: F401  (re-export)
from ui.animations import spinner, typewriter  # noqa: F401
from ui.console import console
from ui.panels import (boxed, footer, header, kv_panel, stat_card, status_bar,  # noqa: F401
                       status_dot)
from ui.tables import data_table, distribution_bars, meter, repo_table, vis_badge  # noqa: F401


class GoBack(Exception):
    """Raised when the operator types 'b' / 'back' at any prompt: return one level up."""


BACK_WORDS = ("b", "back")
BACK_HINT = " [muted](b=back)[/]"


def clear() -> None:
    console.clear()


# ------------------------------------------------------------------ messages
def info(msg: str) -> None:
    console.print(f"[cyan][*][/] {msg}")


def ok(msg: str) -> None:
    console.print(f"[ok][+][/] {msg}")


def warn(msg: str) -> None:
    console.print(f"[warn][!][/] {msg}")


def error(msg: str) -> None:
    console.print(f"[danger][x][/] {msg}")


def pause(msg: str = "Press ENTER to go back") -> None:
    footer()
    try:
        console.input(f"[muted]» {msg}…[/]")
    except EOFError:
        pass


# ------------------------------------------------------------------- prompts
def ask(prompt: str, default: str | None = None, validator: Callable[[str], bool] | None = None,
        error_msg: str = "Invalid input.", required: bool = False, password: bool = False,
        back: bool = True) -> str | None:
    """Prompt for text. Empty input returns the default (or None) unless required.
    Typing 'b' or 'back' raises GoBack so the screen returns one level up."""
    while True:
        try:
            value = Prompt.ask(f"[purple]›[/] [label]{prompt}[/]{BACK_HINT if back else ''}", default=default,
                               password=password, console=console,
                               show_default=default not in (None, "") and not (back and default in BACK_WORDS))
        except EOFError:
            raise GoBack from None
        value = (value or "").strip()
        if back and value.lower() in BACK_WORDS:
            raise GoBack
        if not value:
            if required:
                warn("This field is required — type 'b' to go back.")
                continue
            return default or None
        if validator and not validator(value):
            error(error_msg)
            continue
        return value


def ask_int(prompt: str, default: int | None = None, minimum: int | None = None,
            maximum: int | None = None) -> int | None:
    while True:
        raw = ask(prompt, str(default) if default is not None else None)
        if raw is None:
            return None
        try:
            n = int(raw)
        except ValueError:
            error("Enter a whole number.")
            continue
        if (minimum is not None and n < minimum) or (maximum is not None and n > maximum):
            error(f"Enter a value between {minimum} and {maximum}.")
            continue
        return n


def ask_choice(prompt: str, options: Sequence[tuple[str, str]], default: str | None = None) -> str | None:
    options = [o for o in options if o[0] not in BACK_WORDS] + [("b", "back")]
    keys = [k for k, _ in options]
    # escape the brackets: "[c]" would otherwise be parsed as a Rich style tag and vanish
    console.print("  " + "  ".join(f"[primary]{escape(f'[{k}]')}[/] [{'muted' if k == 'b' else 'value'}]{label}[/]"
                                   for k, label in options))
    while True:
        raw = ask(prompt, default, back=True)
        if raw is None:
            return None
        if raw.lower() in keys:
            return raw.lower()
        error(f"Choose one of: {', '.join(keys)}")


def confirm(prompt: str, default: bool = False) -> bool:
    try:
        return Confirm.ask(f"[purple]›[/] [label]{prompt}[/]", default=default, console=console)
    except EOFError:
        return default
