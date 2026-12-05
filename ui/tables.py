"""Data tables and small chart widgets."""
from __future__ import annotations

from typing import Sequence

from rich.box import SIMPLE_HEAVY
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from config.theme import CHART_COLORS
from core.models import Repository
from ui.console import console
from utils.helpers import fmt_date, human_number, time_ago, truncate


def vis_badge(vis: str) -> Text:
    vis = (vis or "public").lower()
    return Text(f"■ {vis.upper()}", style="public" if vis == "public" else "private")


def meter(used: int, limit: int, width: int = 24) -> ProgressBar:
    return ProgressBar(total=max(limit, 1), completed=used, width=width,
                       complete_style="danger" if limit and used / limit > 0.8 else "green",
                       finished_style="danger", style="dgreen")


def data_table(title: str = "", expand: bool = True) -> Table:
    return Table(title=f"[primary]◤ {title}[/]" if title else None, title_justify="left", box=SIMPLE_HEAVY,
                 border_style="frame", header_style="accent", expand=expand, pad_edge=False)


def repo_table(repos: Sequence[Repository], title: str = "RESULTS", show_perm: bool = False,
               start: int = 1, compact: bool | None = None) -> Table:
    if compact is None:
        compact = console.size.width < 110
    if compact:
        return _compact_repo_table(repos, title, start)
    t = data_table(title)
    t.add_column("#", style="muted", justify="right", width=4)
    t.add_column("REPOSITORY", style="cyan", overflow="fold", ratio=3)
    t.add_column("OWNER", style="label", no_wrap=True, max_width=16)
    t.add_column("VIS", no_wrap=True, width=10)
    t.add_column("LANG", style="blue", no_wrap=True, max_width=12)
    t.add_column("★ STARS", style="warn", justify="right", width=8)
    t.add_column("⑂ FORKS", style="purple", justify="right", width=8)
    if show_perm:
        t.add_column("PERM", style="label", width=8)
    t.add_column("UPDATED", style="muted", no_wrap=True, width=10)
    t.add_column("DESCRIPTION", style="value", ratio=3, overflow="ellipsis", no_wrap=True)
    for i, r in enumerate(repos, start):
        flags = ""
        if r.archived:
            flags += " [warn]arch[/]"
        if r.fork:
            flags += " [muted]fork[/]"
        row = [str(i), r.name + flags, r.owner.login, vis_badge(r.vis), r.language or "—",
               human_number(r.stargazers_count), human_number(r.forks_count)]
        if show_perm:
            row.append(r.permission_level)
        row += [time_ago(r.pushed_at or r.updated_at), truncate(r.description, 120) or "—"]
        t.add_row(*row)
    return t


def _compact_repo_table(repos: Sequence[Repository], title: str, start: int) -> Table:
    """Narrow-terminal layout: one line per repo + description underneath."""
    t = data_table(title)
    t.add_column("#", style="muted", justify="right", width=3)
    t.add_column("REPOSITORY", ratio=1, overflow="fold")
    t.add_column("★", style="warn", justify="right", width=6)
    for i, r in enumerate(repos, start):
        vis = "[private]◆[/] " if r.private else ""
        meta = f"[blue]{r.language or '—'}[/] [muted]· {time_ago(r.pushed_at or r.updated_at)}[/]"
        desc = truncate(r.description, 90)
        cell = f"{vis}[cyan]{r.full_name}[/]  {meta}" + (f"\n[value]{desc}[/]" if desc else "")
        t.add_row(str(i), cell, human_number(r.stargazers_count))
    return t


def distribution_bars(items: Sequence[tuple[str, float]], width: int = 22, top: int = 6) -> Table:
    """Horizontal percentage bars (a terminal-friendly stand-in for a donut chart)."""
    total = sum(v for _, v in items) or 1
    rows = list(items[:top])
    rest = sum(v for _, v in items[top:])
    if rest:
        rows.append(("Others", rest))
    grid = Table.grid(padding=(0, 1))
    grid.add_column(no_wrap=True)
    grid.add_column(no_wrap=True)
    grid.add_column(justify="right", style="value", no_wrap=True)
    for i, (name, value) in enumerate(rows):
        pct = value * 100 / total
        color = CHART_COLORS[i % len(CHART_COLORS)]
        filled = max(1, round(pct / 100 * width)) if value else 0
        bar = Text("█" * filled, style=color) + Text("░" * (width - filled), style="dgreen")
        grid.add_row(Text.assemble(("● ", color), (name[:14].ljust(14), "value")), bar, f"{pct:5.1f}%")
    return grid


def date_cell(value: str | None) -> str:
    return fmt_date(value)
