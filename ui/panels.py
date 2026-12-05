"""Panels, module headers, footer and status bar."""
from __future__ import annotations

from datetime import datetime
from typing import Iterable

from rich.align import Align
from rich.box import HEAVY, ROUNDED
from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from config.settings import APP_NAME, BRAND, FOOTER, MOTTO, VERSION
from ui.console import console


def header(code: str, title: str, subtitle: str = "") -> None:
    grid = Table.grid(expand=True)
    grid.add_column(justify="left")
    grid.add_column(justify="right")
    grid.add_row(
        Text.assemble(("▌", "purple"), ("MODULE ", "muted"), (code, "primary"), ("  //  ", "muted"), (title, "accent")),
        Text.assemble((BRAND, "primary"), (" · ", "muted"), (APP_NAME, "cyan"), (f" v{VERSION}", "purple")),
    )
    body: list = [grid]
    if subtitle:
        body.append(Text(subtitle, style="muted"))
    console.print(Panel(Group(*body), border_style="frame", box=HEAVY, padding=(0, 1)))


def footer() -> None:
    console.print(Rule(style="frame"))
    console.print(Align.center(Text.assemble(("SYSTEM DEVELOPED BY ", "muted"), (BRAND, "primary"),
                                             ("   ·   ", "muted"), (MOTTO, "purple"))))


def status_bar(authenticated: bool, prompt: str = "Select menu option") -> Table:
    link = "AUTHENTICATED" if authenticated else "GUEST"
    left = Text.assemble(("◆ ", "primary"), ("ASSYAREF@GITHUB-RECON", "primary"), (":~$ ", "cyan"),
                         (prompt, "value"), no_wrap=True, overflow="ellipsis")
    right = Text.assemble(("◆ ", "primary"), ("SECURE CONNECTION", "cyan"), (" │ ", "muted"),
                          ("GitHub REST API", "cyan"), (" │ ", "muted"), (link, "purple"), (" │ ", "muted"),
                          (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "value"), no_wrap=True, overflow="ellipsis")
    grid = Table.grid(expand=True)
    if console.size.width < 120:
        grid.add_column()
        grid.add_row(right)
        grid.add_row(left)
        return grid
    grid.add_column(justify="left")
    grid.add_column(justify="right")
    grid.add_row(left, right)
    return grid


def status_dot(ok_: bool | None, text: str) -> Text:
    if ok_ is None:
        return Text.assemble(("◌ ", "warn"), (text, "warn"))
    return Text.assemble(("● ", "ok" if ok_ else "danger"), (text, "value" if ok_ else "danger"))


def kv_panel(title: str, rows: Iterable[tuple[str, object]], border: str = "frame") -> Panel:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="label", no_wrap=True)
    grid.add_column(style="value", overflow="fold")
    for k, v in rows:
        grid.add_row(k, v if isinstance(v, Text) else Text(str(v) if v not in (None, "") else "—"))
    return Panel(grid, title=f"[primary]◤ {title}[/]", title_align="left", border_style=border,
                 box=ROUNDED, padding=(0, 1))


def boxed(renderable: RenderableType, title: str = "", border: str = "frame") -> Panel:
    return Panel(renderable, title=f"[primary]◤ {title}[/]" if title else None, title_align="left",
                 border_style=border, box=ROUNDED, padding=(0, 1))


def stat_card(icon: str, label: str, value: str, extra: RenderableType | None = None,
              color: str = "accent") -> Panel:
    body: list = [Text.assemble((f"{icon} ", "purple"), (label, "label"), no_wrap=True, overflow="ellipsis"),
                  Text(value, style=f"{color}", no_wrap=True, overflow="ellipsis")]
    body.append(extra if extra is not None else Text(" "))  # uniform card height
    return Panel(Group(*body), border_style="frame", box=ROUNDED, padding=(0, 1))
