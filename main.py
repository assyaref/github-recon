"""ASSYAREF.DEV | GITHUB RECON — GitHub Repository Intelligence & Discovery Terminal.

    python main.py                     interactive tactical terminal
    python main.py fastapi             keyword in -> repositories out (no menu)
    python main.py "react admin" -n 50 --sort stars
"""
from __future__ import annotations

import argparse
import sys

if sys.version_info < (3, 11):
    sys.exit("GITHUB RECON requires Python 3.11 or newer.")

from config.settings import APP_NAME, BRAND, VERSION  # noqa: E402

SORT_CHOICES = ["best", "stars", "forks", "updated", "created"]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="github-recon", description=f"{BRAND} | {APP_NAME} v{VERSION}")
    p.add_argument("keyword", nargs="*", help="search keyword — prints matching repositories and exits")
    p.add_argument("-n", "--limit", type=int, default=None, help="number of results (default: settings, max 1000)")
    p.add_argument("-s", "--sort", choices=SORT_CHOICES, default="best")
    vis = p.add_mutually_exclusive_group()
    vis.add_argument("--public", action="store_true", help="public repositories only")
    vis.add_argument("--private", action="store_true", help="private repositories your token can access")
    p.add_argument("--json", action="store_true", help="print results as JSON")
    p.add_argument("--version", action="version", version=f"{BRAND} {APP_NAME} {VERSION}")
    p.add_argument("--no-anim", action="store_true", help="skip boot animations")
    p.add_argument("--simple", action="store_true", help="numbered menus instead of arrow-key navigation")
    return p


def direct_search(ctx, args) -> int:
    """Non-interactive: keyword in, repositories out."""
    import json

    from modules.global_search import SearchCriteria, looks_like_repo_url, search
    from ui.components import console, error, footer, repo_table, spinner, warn
    from utils.validators import parse_repo

    keyword = " ".join(args.keyword)
    if args.private and not ctx.authenticated:
        error("--private needs a GitHub token (GITHUB_TOKEN in .env, or a profile in AUTHENTICATION CENTER).")
        return 2
    if looks_like_repo_url(keyword):
        keyword = f"repo:{parse_repo(keyword)}"
    visibility = "public" if args.public else "private" if args.private else None
    limit = max(1, min(args.limit or ctx.settings.max_results, 1000))
    criteria = SearchCriteria(keyword=keyword, visibility=visibility,
                              sort=None if args.sort == "best" else args.sort)
    with spinner(f"Searching GitHub for '{keyword}'…"):
        repos, total, incomplete, q = search(ctx, criteria, limit)
    records = [r.to_record() for r in repos]
    ctx.set_result(f"cli search: {q}", "repositories", records, module="cli_search", query=q)
    if args.json:
        print(json.dumps({"query": q, "total_count": total, "results": records}, indent=2, ensure_ascii=False))
        return 0
    console.print(repo_table(repos, f"{len(repos)} of {total:,} repositories · {q}", show_perm=ctx.authenticated))
    if not repos:
        warn("No repositories matched.")
    if incomplete:
        warn("GitHub returned incomplete results (server-side timeout).")
    if not ctx.authenticated:
        console.print("[muted]guest mode — public repositories only · set GITHUB_TOKEN to include your private repos[/]")
    footer()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.simple:
        import os
        os.environ["RECON_SIMPLE_MENU"] = "1"

    from core.context import AppContext
    from core.github_client import GitHubAPIError
    from ui.components import console, error
    from ui.menu import run

    try:
        if args.keyword:
            ctx = AppContext.create()
            return direct_search(ctx, args)
        with console.status("[accent]Booting GITHUB RECON…[/]", spinner="dots12", spinner_style="green"):
            ctx = AppContext.create()
        run(ctx, animated=not args.no_anim)
    except KeyboardInterrupt:
        console.print("\n[warn]Session interrupted by operator.[/]  [muted]// ASSYAREF.DEV[/]")
        return 130
    except GitHubAPIError as exc:
        error(str(exc))
        return 1
    except Exception as exc:  # last-resort guard; details are in data/logs/recon.log
        from utils.logger import get_logger
        get_logger("main").exception("Fatal error")
        error(f"Fatal error: {type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
