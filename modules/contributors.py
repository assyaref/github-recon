"""MODULE 09 — CONTRIBUTOR ANALYSIS."""
from __future__ import annotations

from rich.box import SIMPLE_HEAVY
from rich.table import Table

from core.context import AppContext
from core.models import Contributor
from ui.components import ask, ask_int, console, header, meter, pause, spinner, warn


def rank(contributors: list[Contributor]) -> list[dict]:
    """Rank by contributions (ties share a rank) and compute each share of the total."""
    ordered = sorted(contributors, key=lambda c: (-c.contributions, c.display.lower()))
    total = sum(c.contributions for c in ordered) or 1
    out: list[dict] = []
    prev, current_rank = None, 0
    for pos, c in enumerate(ordered, 1):
        if c.contributions != prev:
            current_rank, prev = pos, c.contributions
        out.append({
            "rank": current_rank,
            "username": c.display,
            "contributions": c.contributions,
            "share_pct": round(c.contributions * 100 / total, 2),
            "type": c.type,
            "profile_url": c.html_url,
        })
    return out


def show(ctx: AppContext, repo: str, limit: int = 100) -> None:
    with spinner(f"Analyzing contributors of {repo}…"):
        contributors = ctx.client.list_contributors(repo, limit=limit)
    if not contributors:
        warn("No contributor data (empty repository, or statistics still being computed by GitHub).")
        pause()
        return
    ranked = rank(contributors)
    top = ranked[0]["contributions"] or 1
    t = Table(box=SIMPLE_HEAVY, header_style="primary", border_style="dgreen", expand=True)
    t.add_column("#", style="muted", justify="right", width=4)
    t.add_column("RANK", style="primary", justify="right", width=5)
    t.add_column("USERNAME", style="cyan", no_wrap=True)
    t.add_column("COMMITS", style="warn", justify="right", width=8)
    t.add_column("SHARE", justify="right", width=7)
    t.add_column("ACTIVITY", width=22)
    t.add_column("PROFILE URL", style="muted", overflow="fold")
    for row, r in enumerate(ranked, 1):
        bot = " [muted](bot)[/]" if r["type"] == "Bot" else ""
        t.add_row(str(row), f"#{r['rank']}", r["username"] + bot, str(r["contributions"]), f"{r['share_pct']}%",
                  meter(r["contributions"], top, 20), r["profile_url"] or "—")
    console.print(t)
    total = sum(r["contributions"] for r in ranked)
    console.print(f"[muted]contributors listed:[/] [primary]{len(ranked)}[/]  ·  "
                  f"[muted]contributions:[/] [warn]{total:,}[/]  ·  [muted]top:[/] [cyan]{ranked[0]['username']}[/]")
    ctx.set_result(f"contributors of {repo}", "contributors",
                   [{"repository": repo} | r for r in ranked], module="contributors", query=repo)
    while True:
        pick = ask("Row # to view public profile (ENTER = back)")
        if not pick:
            return
        if not pick.isdigit() or not 1 <= int(pick) <= len(ranked):
            warn("Enter a row number from the table.")
            continue
        login = ranked[int(pick) - 1]["username"]
        if login.endswith("(anon)"):
            warn("Anonymous contributors have no GitHub profile.")
            continue
        from modules.user_intelligence import show_profile
        show_profile(ctx, login)
        return


def screen(ctx: AppContext) -> None:
    from modules.repository import ask_repo
    header("09", "CONTRIBUTOR ANALYSIS", "Contributor ranking by commit count on the default branch.")
    repo = ask_repo()
    if not repo:
        return
    limit = ask_int("Max contributors", 50, 1, 500) or 50
    show(ctx, repo, limit)
