"""MODULE 10 — REPOSITORY ANALYTICS.

A metadata report built only from GitHub API data. It describes popularity and
activity; it never labels a repository as malicious or vulnerable.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from rich.table import Table

from core.context import AppContext
from core.github_client import GitHubAPIError
from core.models import Branch, Contributor, Repository
from modules.contributors import rank
from ui.components import (ask_choice, boxed, console, distribution_bars, header, info, kv_panel,
                           pause, spinner, warn)
from utils.helpers import fmt_date, human_number, human_size, parse_iso

DISCLAIMER = ("Metadata-only analysis. Popularity and activity indicators say nothing about code "
              "quality, safety or vulnerabilities.")


def activity_status(days_since_push: int | None) -> str:
    if days_since_push is None:
        return "unknown"
    if days_since_push <= 30:
        return "active"
    if days_since_push <= 180:
        return "maintained"
    if days_since_push <= 365:
        return "slowing"
    return "dormant"


def language_shares(langs: dict[str, int]) -> list[dict[str, Any]]:
    total = sum(langs.values()) or 1
    return [{"language": k, "bytes": v, "share_pct": round(v * 100 / total, 2)}
            for k, v in sorted(langs.items(), key=lambda kv: -kv[1])]


def commit_activity(commits: list[dict], now: datetime) -> dict[str, Any]:
    dates = []
    authors: set[str] = set()
    for c in commits:
        info_ = (c.get("commit") or {}).get("committer") or (c.get("commit") or {}).get("author") or {}
        dt = parse_iso(info_.get("date"))
        if dt:
            dates.append(dt)
        login = (c.get("author") or {}).get("login") or ((c.get("commit") or {}).get("author") or {}).get("name")
        if login:
            authors.add(login)
    within = lambda d: sum(1 for x in dates if (now - x).days <= d)  # noqa: E731
    return {
        "sampled": len(commits), "last_30d": within(30), "last_90d": within(90), "last_365d": within(365),
        "distinct_authors": len(authors),
        "latest": max(dates).strftime("%Y-%m-%d") if dates else None,
        "oldest_in_sample": min(dates).strftime("%Y-%m-%d") if dates else None,
    }


def build_report(repo: Repository, langs: dict[str, int], branches: list[Branch] | None,
                 contributors: list[Contributor] | None, commits: list[dict] | None,
                 now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    created, pushed = parse_iso(repo.created_at), parse_iso(repo.pushed_at or repo.updated_at)
    age_days = (now - created).days if created else None
    since_push = (now - pushed).days if pushed else None
    report: dict[str, Any] = {
        "repository": repo.full_name, "owner": repo.owner.login, "visibility": repo.vis,
        "description": repo.description or "",
        "stars": repo.stargazers_count, "forks": repo.forks_count, "watchers": repo.watchers,
        "open_issues": repo.open_issues_count,
        "fork_to_star_ratio": round(repo.forks_count / repo.stargazers_count, 3) if repo.stargazers_count else None,
        "stars_per_year": round(repo.stargazers_count / (age_days / 365), 1) if age_days and age_days >= 30 else None,
        "created": fmt_date(repo.created_at), "last_push": fmt_date(repo.pushed_at or repo.updated_at),
        "age_days": age_days, "days_since_last_push": since_push, "activity_status": activity_status(since_push),
        "license": (repo.license.spdx_id or repo.license.name) if repo.license else "none detected",
        "primary_language": repo.language or "", "languages": language_shares(langs),
        "default_branch": repo.default_branch, "archived": repo.archived, "fork": repo.fork,
        "size": human_size(repo.size * 1024), "topics": ", ".join(repo.topics),
    }
    if branches is not None:
        report["branches_total"] = len(branches)
        report["branches_protected"] = sum(1 for b in branches if b.protected)
    if contributors is not None:
        ranked = rank(contributors)
        report["contributors_listed"] = len(ranked)
        report["top_contributor"] = ranked[0]["username"] if ranked else None
        report["top_contributor_share_pct"] = ranked[0]["share_pct"] if ranked else None
    if commits is not None:
        report["commit_activity"] = commit_activity(commits, now)
    return report


def flat_record(report: dict[str, Any]) -> dict[str, Any]:
    """Flatten nested parts so the report exports cleanly to CSV/TXT/HTML."""
    out = {k: v for k, v in report.items() if k not in ("languages", "commit_activity")}
    out["languages"] = ", ".join(f"{l['language']} {l['share_pct']}%" for l in report.get("languages", []))
    for k, v in (report.get("commit_activity") or {}).items():
        out[f"commits_{k}"] = v
    return out


def gather(ctx: AppContext, full_name: str) -> dict[str, Any]:
    repo = ctx.client.get_repo(full_name)
    langs = ctx.client.get_languages(full_name)
    notes: list[str] = []

    def optional(label: str, fn):
        try:
            return fn()
        except GitHubAPIError as exc:  # e.g. empty repository (409) or no permission
            notes.append(f"{label}: {exc}")
            return None
    branches = optional("branches", lambda: ctx.client.list_branches(full_name, limit=300))
    contributors = optional("contributors", lambda: ctx.client.list_contributors(full_name, limit=100))
    commits = optional("commit history", lambda: ctx.client.list_commits(full_name, limit=100))
    report = build_report(repo, langs, branches, contributors, commits)
    report["_notes"] = notes
    return report


def render(report: dict[str, Any]) -> None:
    def fmt(v):
        return "—" if v is None else v
    console.print(kv_panel(f"REPOSITORY ANALYTICS // {report['repository']}", [
        ("VISIBILITY", report["visibility"].upper()),
        ("STARS / FORKS", f"{human_number(report['stars'])} / {human_number(report['forks'])}"),
        ("WATCHERS / ISSUES", f"{human_number(report['watchers'])} / {human_number(report['open_issues'])}"),
        ("FORK : STAR RATIO", fmt(report["fork_to_star_ratio"])),
        ("STARS PER YEAR", fmt(report["stars_per_year"])),
        ("CREATED", f"{report['created']}  (age {fmt(report['age_days'])} days)"),
        ("LAST ACTIVITY", f"{report['last_push']}  ({fmt(report['days_since_last_push'])} days ago)"),
        ("ACTIVITY STATUS", report["activity_status"].upper()),
        ("LICENSE", report["license"]),
        ("BRANCHES", f"{fmt(report.get('branches_total'))} total · {fmt(report.get('branches_protected'))} protected"),
        ("CONTRIBUTORS", f"{fmt(report.get('contributors_listed'))} listed · top {fmt(report.get('top_contributor'))} "
                         f"({fmt(report.get('top_contributor_share_pct'))}%)"),
        ("SIZE", report["size"]),
        ("FLAGS", ", ".join(f for f in ("archived", "fork") if report.get(f)) or "—"),
    ]))
    langs = report.get("languages") or []
    if langs:
        console.print(boxed(distribution_bars([(l["language"], l["bytes"]) for l in langs], width=30, top=8),
                            "LANGUAGE DISTRIBUTION (bytes of code)"))
    ca = report.get("commit_activity")
    if ca:
        t = Table.grid(padding=(0, 3))
        for _ in range(6):
            t.add_column(justify="center")
        t.add_row(*[f"[label]{h}[/]" for h in ("SAMPLED", "LAST 30D", "LAST 90D", "LAST 365D", "AUTHORS", "LATEST")])
        t.add_row(*[f"[primary]{fmt(ca[k])}[/]" for k in ("sampled", "last_30d", "last_90d", "last_365d",
                                                          "distinct_authors", "latest")])
        console.print(boxed(t, "COMMIT ACTIVITY (most recent commits on the default branch)"))
    for note in report.get("_notes", []):
        warn(f"unavailable — {note}")
    info(DISCLAIMER)


def screen(ctx: AppContext) -> None:
    from modules.repository import ask_repo
    header("10", "REPOSITORY ANALYTICS", "Popularity, activity, language, branch and contributor analytics.")
    repo = ask_repo()
    if not repo:
        return
    with spinner(f"Compiling analytics for {repo}…"):
        report = gather(ctx, repo)
    render(report)
    ctx.set_result(f"analytics {repo}", "analytics", [flat_record(report)], module="analytics", query=repo)
    if ask_choice("Export this report?", [("y", "yes"), ("n", "no")], default="n") == "y":
        from modules import export
        export.quick_export(ctx)
    pause()

