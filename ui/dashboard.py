"""Main dashboard: status cards, quick stats, language distribution and system info.

Every number shown comes from a live API response or from the local SQLite
history of repositories the API actually returned — nothing is fabricated.
"""
from __future__ import annotations

import platform
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime

from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from config.settings import VERSION
from core.context import AppContext
from core.github_client import GitHubAPIError
from ui.console import console
from ui.panels import stat_card, status_bar, status_dot
from ui.tables import distribution_bars, meter
from utils.helpers import format_duration, human_number


@dataclass
class SystemStatus:
    api_ok: bool
    latency_ms: int | None
    api_error: str | None
    core_remaining: int | None = None
    core_limit: int | None = None
    core_reset: int | None = None
    search_remaining: int | None = None
    search_limit: int | None = None
    inventory_total: int | None = None
    inventory_private: int | None = None
    capped: bool = False
    inventory_error: str | None = None
    stats: dict = field(default_factory=dict)
    languages: list = field(default_factory=list)


def collect_status(ctx: AppContext, with_inventory: bool = True) -> SystemStatus:
    t0 = time.perf_counter()
    try:
        rl = ctx.client.rate_limit()
        st = SystemStatus(True, int((time.perf_counter() - t0) * 1000), None)
        res = rl.get("resources", {})
        core, search = res.get("core", {}), res.get("search", {})
        st.core_remaining, st.core_limit, st.core_reset = core.get("remaining"), core.get("limit"), core.get("reset")
        st.search_remaining, st.search_limit = search.get("remaining"), search.get("limit")
    except GitHubAPIError as exc:
        st = SystemStatus(False, None, str(exc))
    if st.api_ok and with_inventory and ctx.authenticated:
        try:
            repos = ctx.accessible_repos()
            st.inventory_total = len(repos)
            st.inventory_private = sum(1 for r in repos if r.private)
            st.capped = ctx.inventory_capped
        except GitHubAPIError as exc:
            st.inventory_error = str(exc)
    st.stats = ctx.db.stats()
    st.languages = ctx.db.language_distribution()
    return st


# ------------------------------------------------------------------ pieces
def cards(ctx: AppContext, st: SystemStatus) -> Table:
    s = st.stats
    if ctx.authenticated and st.inventory_private is not None:
        priv = f"{st.inventory_private}{'+' if st.capped else ''}"
    elif ctx.authenticated:
        priv = "error" if st.inventory_error else "—"
    else:
        priv = "LOGIN REQUIRED"
    if st.core_limit:
        used = st.core_limit - (st.core_remaining or 0)
        rate = stat_card("◔", "API Rate Limit", f"{st.core_remaining:,} / {st.core_limit:,}",
                         meter(used, st.core_limit, 18), "primary")
    else:
        rate = stat_card("◔", "API Rate Limit", "OFFLINE", None, "danger")
    cells = [
        stat_card("▤", "Total Repos Found", f"{s.get('total', 0):,}"),
        stat_card("▣", "Private Repos (Auth)", priv, None, "private" if ctx.authenticated else "muted"),
        stat_card("★", "Total Stars", human_number(s.get("stars", 0)), None, "warn"),
        stat_card("⑂", "Total Forks", human_number(s.get("forks", 0)), None, "purple"),
        stat_card("⌂", "Organizations", f"{s.get('orgs', 0):,}"),
        rate,
    ]
    per_row = 6 if console.size.width >= 120 else 3
    grid = Table.grid(expand=True, padding=(0, 0))
    for _ in range(per_row):
        grid.add_column(ratio=1)
    for i in range(0, len(cells), per_row):
        grid.add_row(*cells[i:i + per_row])
    return grid


def quick_stats(st: SystemStatus) -> Panel:
    s = st.stats
    g = Table.grid(padding=(0, 1))
    g.add_column(style="label", no_wrap=True)
    g.add_column(style="value", justify="right", no_wrap=True)
    g.add_row("Public Repos Found", f"{s.get('public', 0):,}")
    g.add_row("Private Repos Found", f"{s.get('private', 0):,}")
    g.add_row("Total Stars", f"{s.get('stars', 0):,}")
    g.add_row("Total Forks", f"{s.get('forks', 0):,}")
    g.add_row("Languages Detected", f"{s.get('languages', 0):,}")
    g.add_row("Searches Run", f"{s.get('searches', 0):,}")
    g.add_row("Total Search Results", f"{s.get('results', 0):,}")
    return Panel(g, title="[primary]▥ QUICK STATS[/]", title_align="left", border_style="frame")


def language_panel(st: SystemStatus) -> Panel:
    if st.languages:
        body: RenderableType = distribution_bars(st.languages, width=18, top=5)
    else:
        body = Text("No data yet — run a search to\nbuild the language profile.", style="muted")
    return Panel(body, title="[primary]◕ LANGUAGE DISTRIBUTION[/]", title_align="left", border_style="frame",
                 subtitle="[muted]from discovered repos[/]", subtitle_align="right")


def system_panel(ctx: AppContext, st: SystemStatus) -> Panel:
    g = Table.grid(padding=(0, 1))
    g.add_column(style="label", no_wrap=True)
    g.add_column(no_wrap=True)
    if st.api_ok:
        g.add_row("GitHub API", status_dot(True, f"ONLINE {st.latency_ms} ms"))
    else:
        g.add_row("GitHub API", status_dot(False, "OFFLINE"))
    src = {"ENV": "ENV TOKEN", "PROFILE": f"PROFILE {ctx.resolved.profile}", "GUEST": "GUEST"}
    if ctx.authenticated:
        g.add_row("Authentication", status_dot(True, src[ctx.resolved.source]))
    elif ctx.auth_error:
        g.add_row("Authentication", status_dot(False, "TOKEN ERROR"))
    else:
        g.add_row("Authentication", status_dot(None, "GUEST MODE"))
    g.add_row("Active Account", Text(ctx.username or "—", style="primary" if ctx.username else "muted"))
    if st.search_limit:
        g.add_row("Search Quota", Text(f"{st.search_remaining}/{st.search_limit} per min", style="value"))
    g.add_row("Session Time", Text(format_duration(time.time() - ctx.started_at), style="value"))
    g.add_row("Python", Text(platform.python_version(), style="value"))
    g.add_row("Platform", Text(f"{platform.system()} {platform.release()}", style="value"))
    g.add_row("Database", Text("Connected", style="ok"))
    g.add_row("Version", Text(VERSION, style="purple"))
    return Panel(g, title="[primary]⚙ SYSTEM INFO[/]", title_align="left", border_style="frame")


def side_panels(ctx: AppContext, st: SystemStatus) -> Group:
    top = Table.grid(expand=True)
    top.add_column(ratio=1)
    top.add_column(ratio=1)
    top.add_row(quick_stats(st), system_panel(ctx, st))
    return Group(top, language_panel(st))


def body(ctx: AppContext, st: SystemStatus, menu_panel: RenderableType) -> Group:
    if console.size.width < 110:  # narrow terminal: menu only, side panels collapse to one line
        s = st.stats
        line = Text.assemble(("repos ", "muted"), (f"{s.get('total', 0):,}", "primary"),
                             ("  ·  searches ", "muted"), (f"{s.get('searches', 0):,}", "primary"),
                             ("  ·  ", "muted"), (ctx.username or "guest", "purple"))
        return Group(menu_panel, line, status_bar(ctx.authenticated, "Select (00-15)"))
    grid = Table.grid(expand=True)
    grid.add_column(ratio=2)
    grid.add_column(ratio=3)
    grid.add_row(menu_panel, side_panels(ctx, st))
    return Group(grid, status_bar(ctx.authenticated, "Select menu option (00-15)"))


def render_dashboard(ctx: AppContext, st: SystemStatus) -> Group:
    """Header-less dashboard (used by tests and non-interactive mode)."""
    warn_line = Text("")
    if ctx.auth_error:
        warn_line = Text(f"! {ctx.auth_error}", style="danger")
    elif st.inventory_error:
        warn_line = Text(f"! inventory: {st.inventory_error}", style="warn")
    return Group(cards(ctx, st), warn_line) if warn_line.plain else Group(cards(ctx, st))


def show_dashboard(ctx: AppContext, st: SystemStatus) -> None:
    console.print(render_dashboard(ctx, st))


def snapshot_time() -> str:
    return datetime.now().strftime("%H:%M:%S")


def python_ok() -> bool:
    return sys.version_info >= (3, 11)
