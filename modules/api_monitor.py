"""MODULE 13 — API MONITOR: quota, response times, errors and pagination."""
from __future__ import annotations

import time
from datetime import datetime

from rich.console import Group
from rich.live import Live
from rich.table import Table

from core.context import AppContext
from core.github_client import GitHubAPIError
from ui.components import (ask_choice, boxed, console, data_table, header, info, meter, pause,
                           status_dot)

WATCH_SECONDS = 60
WATCH_INTERVAL = 5

HANDLED = [
    ("401", "Invalid / expired credentials → AuthenticationError, guest fallback"),
    ("403", "Permission denied, SSO, or primary rate limit → clear message + reset time"),
    ("404", "Not found or not accessible with current credentials"),
    ("422", "Invalid search query / validation failure"),
    ("429", "Secondary rate limit → one automatic retry after Retry-After (≤10s)"),
    ("—", "Network timeout / connection failure → wrapped error, app keeps running"),
]


def rows_from(rate: dict, now: float | None = None) -> list[dict]:
    now = now or time.time()
    out = []
    for name, r in sorted((rate.get("resources") or {}).items()):
        limit, remaining = int(r.get("limit", 0)), int(r.get("remaining", 0))
        reset = int(r.get("reset", 0))
        out.append({
            "resource": name, "limit": limit, "used": int(r.get("used", limit - remaining)),
            "remaining": remaining, "reset_in": max(0, reset - int(now)),
            "reset_at": datetime.fromtimestamp(reset).strftime("%H:%M:%S") if reset else "—",
        })
    return out


def quota_table(ctx: AppContext) -> Table:
    t0 = time.perf_counter()
    try:
        data = rows_from(ctx.client.rate_limit())
        online, latency = True, int((time.perf_counter() - t0) * 1000)
    except GitHubAPIError:
        data, online, latency = [], False, None
    t = data_table(f"RATE LIMITS  ·  {datetime.now():%H:%M:%S}  ·  "
                   f"{'AUTHENTICATED' if ctx.authenticated else 'GUEST'}  ·  "
                   f"{'ONLINE ' + str(latency) + ' ms' if online else 'OFFLINE'}")
    t.add_column("RESOURCE", style="cyan")
    t.add_column("USAGE", width=26)
    t.add_column("USED", justify="right")
    t.add_column("REMAINING", justify="right", style="primary")
    t.add_column("LIMIT", justify="right", style="muted")
    t.add_column("RESETS", justify="right", style="value")
    for r in data:
        if not r["limit"] or r["resource"] not in ("core", "search", "graphql", "code_search", "integration_manifest"):
            continue
        m, s = divmod(r["reset_in"], 60)
        t.add_row(r["resource"], meter(r["used"], r["limit"], 24), str(r["used"]), str(r["remaining"]),
                  str(r["limit"]), f"{r['reset_at']} ({m}m{s:02d}s)")
    return t


def telemetry(ctx: AppContext) -> Group:
    mon = ctx.client.monitor
    lat = mon.latency_stats()
    g = Table.grid(padding=(0, 3))
    for _ in range(7):
        g.add_column(justify="center")
    g.add_row(*[f"[label]{h}[/]" for h in ("REQUESTS", "AVG ms", "MIN ms", "MAX ms", "P95 ms", "ERROR %", "PAGES")])
    g.add_row(f"[primary]{mon.total_requests}[/]", f"[primary]{lat['avg']}[/]", f"[value]{lat['min']}[/]",
              f"[value]{lat['max']}[/]", f"[value]{lat['p95']}[/]",
              f"[{'danger' if mon.error_rate() > 10 else 'primary'}]{mon.error_rate():.1f}[/]",
              f"[purple]{mon.pages_fetched}[/]")
    parts: list = [boxed(g, "SESSION TELEMETRY")]
    pg = mon.last_pagination
    if pg:
        parts.append(boxed(f"[muted]endpoint[/] [cyan]{pg['path']}[/]  [muted]page[/] [primary]{pg['page']}[/]  "
                           f"[muted]items[/] [primary]{pg['items']}[/]  [muted]more pages[/] "
                           f"{'[warn]yes[/]' if pg['has_next'] else '[ok]no[/]'}", "PAGINATION STATUS"))
    errs = mon.recent_errors(8)
    if errs:
        t = data_table("RECENT REQUEST ERRORS")
        t.add_column("TIME", style="muted")
        t.add_column("STATUS", style="danger")
        t.add_column("ENDPOINT", style="cyan", overflow="fold")
        t.add_column("ERROR", style="value")
        for e in errs:
            t.add_row(e["time"], str(e["status"]), e["path"], e["error"])
        parts.append(t)
    else:
        parts.append(status_dot(True, "No request errors this session."))
    return Group(*parts)


def handled_table() -> Table:
    t = data_table("ERROR HANDLING MATRIX", expand=False)
    t.add_column("HTTP", style="warn")
    t.add_column("HANDLING", style="value")
    for code, text in HANDLED:
        t.add_row(code, text)
    return t


def screen(ctx: AppContext) -> None:
    header("13", "API MONITOR", "Quota, response times, errors and pagination. Polling /rate_limit is free.")
    console.print(quota_table(ctx))
    console.print(telemetry(ctx))
    console.print(handled_table())
    if not ctx.authenticated:
        info("Guest limit: 60 core requests/hour, 10 searches/minute. A token raises this to 5,000/hour, 30/minute.")
    if ask_choice("Mode", [("w", f"live watch {WATCH_SECONDS}s")], default="b") == "w":
        info("Live watch — Ctrl+C to stop.")
        try:
            with Live(Group(quota_table(ctx), telemetry(ctx)), console=console, refresh_per_second=2) as live:
                end = time.time() + WATCH_SECONDS
                while time.time() < end:
                    time.sleep(WATCH_INTERVAL)
                    live.update(Group(quota_table(ctx), telemetry(ctx)))
        except KeyboardInterrupt:
            pass
        pause()
