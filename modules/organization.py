"""MODULE 05 — ORGANIZATION EXPLORER."""
from __future__ import annotations

from rich.table import Table
from rich.text import Text

from core.context import AppContext
from core.github_client import GitHubAPIError, NotFoundError
from core.models import Organization, Repository
from modules.private_search import matches
from modules.repository import browse_results
from ui.components import (ask, ask_choice, boxed, console, distribution_bars, error, header, info, kv_panel,
                           pause, spinner)
from utils.helpers import parse_iso
from utils.helpers import fmt_date, human_number
from utils.validators import sanitize_query, validate_username


def org_rows(org: Organization, repos: list[Repository]) -> list[tuple[str, object]]:
    priv = sum(1 for r in repos if r.private)
    return [
        ("ORGANIZATION", Text(org.login, style="primary")),
        ("NAME", org.name or "—"),
        ("DESCRIPTION", org.description or "—"),
        ("LOCATION", org.location or "—"),
        ("WEBSITE", org.blog or "—"),
        ("PUBLIC REPOS", human_number(org.public_repos)),
        ("FOLLOWERS", human_number(org.followers)),
        ("CREATED", fmt_date(org.created_at)),
        ("REPOS VISIBLE TO YOU", f"{len(repos)}  (public {len(repos) - priv} · private {priv})"),
        ("PROFILE URL", org.html_url),
    ]


def languages(repos: list[Repository]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for r in repos:
        if r.language:
            counts[r.language] = counts.get(r.language, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def activity(repos: list[Repository], now=None) -> dict[str, int]:
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    ages = [(now - d).days for d in (parse_iso(r.pushed_at or r.updated_at) for r in repos) if d]
    return {"30d": sum(1 for a in ages if a <= 30), "90d": sum(1 for a in ages if a <= 90),
            "365d": sum(1 for a in ages if a <= 365), "older": sum(1 for a in ages if a > 365)}


def summarize(repos: list[Repository]) -> dict:
    return {
        "total": len(repos),
        "private": sum(1 for r in repos if r.private),
        "archived": sum(1 for r in repos if r.archived),
        "stars": sum(r.stargazers_count for r in repos),
        "top": max(repos, key=lambda r: r.stargazers_count).full_name if repos else None,
    }


def explore(ctx: AppContext, login: str) -> None:
    with spinner(f"Mapping organization {login}…"):
        org = ctx.client.get_org(login)
        # type=all returns public repos for everyone and private ones only if the token is authorized.
        repos = ctx.client.list_org_repos(org.login, "all", limit=1000)
    console.print(kv_panel(f"ORGANIZATION EXPLORER // {org.login}", org_rows(org, repos)))
    s = summarize(repos)
    console.print(f"[muted]stars total:[/] [warn]{human_number(s['stars'])}[/]  ·  "
                  f"[muted]archived:[/] {s['archived']}  ·  [muted]top repo:[/] [cyan]{s['top'] or '—'}[/]")
    langs = languages(repos)
    if langs:
        console.print(boxed(distribution_bars(langs, width=28, top=7), "LANGUAGE DISTRIBUTION (primary language)"))
    act = activity(repos)
    console.print(f"[muted]repository activity —[/] pushed ≤30d [primary]{act['30d']}[/]  ·  ≤90d "
                  f"[primary]{act['90d']}[/]  ·  ≤1y [primary]{act['365d']}[/]  ·  older [muted]{act['older']}[/]")
    ctx.set_result(f"organization {org.login}", "organization",
                   [org.model_dump() | {"repos_visible": len(repos), "languages": ", ".join(l for l, _ in langs)}],
                   module="organization", query=org.login)
    if not ctx.authenticated:
        info("Guest mode: only public organization repositories are listed.")
    if ask_choice("Show public members?", [("y", "yes"), ("n", "no")], default="n") == "y":
        with spinner("Listing public members…"):
            members = ctx.client.list_org_public_members(org.login, limit=100)
        if members:
            console.print(boxed("  ".join(f"[cyan]{m.get('login')}[/]" for m in members),
                                f"PUBLIC MEMBERS ({len(members)}{'+' if len(members) >= 100 else ''})"))
        else:
            info("No public members (membership may be private).")
    kw = ask("Filter repositories by keyword (ENTER = all)") or ""
    hits = [r for r in repos if matches(r, kw)]
    hits.sort(key=lambda r: r.stargazers_count, reverse=True)
    ctx.set_result(f"organization {org.login} repos", "repositories", [r.to_record() for r in hits],
                   module="organization", query=f"{org.login} {kw}".strip())
    browse_results(ctx, hits, f"{org.login.upper()} REPOSITORIES", show_perm=ctx.authenticated)


def screen(ctx: AppContext) -> None:
    header("05", "ORGANIZATION EXPLORER", "Organization profile and every repository you are authorized to see.")
    mode = ask_choice("Mode", [("1", "open organization"), ("2", "search organizations"),
                               ("3", "my organizations")], default="1")
    if mode is None:
        return
    login: str | None = None
    if mode == "1":
        login = ask("Organization login", validator=validate_username, error_msg="Invalid organization name.",
                    required=True)
    else:
        if mode == "2":
            term = ask("Search term", required=True)
            if not term:
                return
            with spinner("Querying organization directory…"):
                orgs, _ = ctx.client.search_users(f"{sanitize_query(term)} type:org", limit=25)
        else:
            if not ctx.authenticated:
                error("Listing your organizations requires authentication.")
                pause()
                return
            with spinner("Loading your organization memberships…"):
                orgs = ctx.client.list_my_orgs()
        if not orgs:
            error("No organizations found.")
            pause()
            return
        t = Table(box=None, header_style="primary")
        t.add_column("#", style="muted", justify="right")
        t.add_column("ORGANIZATION", style="cyan")
        t.add_column("DESCRIPTION / URL", style="muted")
        for i, o in enumerate(orgs, 1):
            t.add_row(str(i), o.get("login", ""), o.get("description") or o.get("html_url") or "")
        console.print(t)
        pick = ask("Number to explore (ENTER to go back)")
        if pick and pick.isdigit() and 1 <= int(pick) <= len(orgs):
            login = orgs[int(pick) - 1]["login"]
    if not login:
        return
    try:
        explore(ctx, login)
    except NotFoundError:
        error(f"Organization '{login}' not found (or it is a user account — try USER INTELLIGENCE).")
        pause()
    except GitHubAPIError as exc:
        error(str(exc))
        pause()
