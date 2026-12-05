"""MODULE 06 — REPOSITORY INTELLIGENCE (and the shared result browser)."""
from __future__ import annotations

from typing import Sequence

from rich.text import Text

from core.context import AppContext
from core.github_client import GitHubAPIError
from core.models import Repository
from ui.components import (GoBack, ask, ask_choice, console, error, header, info, kv_panel, pause,
                           repo_table, spinner, vis_badge)
from utils.helpers import fmt_date, human_number, human_size, time_ago
from utils.validators import parse_repo

PAGE_SIZE = 25


def intel_rows(repo: Repository) -> list[tuple[str, object]]:
    lic = repo.license.name if repo.license and repo.license.name else "No license detected"
    return [
        ("REPOSITORY", Text(repo.full_name, style="primary")),
        ("OWNER", f"{repo.owner.login} ({repo.owner.type})"),
        ("DESCRIPTION", repo.description or "—"),
        ("VISIBILITY", vis_badge(repo.vis)),
        ("LANGUAGE", repo.language or "—"),
        ("STARS", human_number(repo.stargazers_count)),
        ("FORKS", human_number(repo.forks_count)),
        ("WATCHERS", human_number(repo.watchers)),
        ("OPEN ISSUES", human_number(repo.open_issues_count)),
        ("DEFAULT BRANCH", repo.default_branch or "—"),
        ("CREATED", fmt_date(repo.created_at, True)),
        ("LAST UPDATED", f"{fmt_date(repo.pushed_at or repo.updated_at, True)}  ({time_ago(repo.pushed_at or repo.updated_at)})"),
        ("LICENSE", lic),
        ("SIZE", human_size(repo.size * 1024)),
        ("TOPICS", ", ".join(repo.topics) or "—"),
        ("FLAGS", ", ".join(f for f, on in (("archived", repo.archived), ("fork", repo.fork)) if on) or "—"),
        ("YOUR PERMISSION", repo.permission_level),
        ("REPOSITORY URL", repo.html_url),
        ("CLONE (HTTPS)", repo.clone_url or "—"),
    ]


def fetch_repo(ctx: AppContext, full_name: str) -> Repository:
    with spinner(f"Acquiring intel on {full_name}…"):
        return ctx.client.get_repo(full_name)


def ask_repo(prompt: str = "Target repository (owner/repo or URL)") -> str | None:
    def _valid(v: str) -> bool:
        try:
            parse_repo(v)
            return True
        except ValueError:
            return False
    raw = ask(prompt, validator=_valid, error_msg="Use owner/repo or a github.com URL.", required=True)
    return parse_repo(raw) if raw else None


def show(ctx: AppContext, full_name: str, standalone: bool = False) -> None:
    """Display the intelligence card for one repository plus quick actions."""
    repo = fetch_repo(ctx, full_name)
    ctx.set_result(f"repository {repo.full_name}", "repository", [repo.to_record()],
                   module="repository", query=repo.full_name)
    while True:
        console.print(kv_panel(f"REPOSITORY INTELLIGENCE // {repo.full_name}", intel_rows(repo)))
        try:
            choice = ask_choice("Action", [("c", "browse code"), ("a", "analytics"), ("r", "branches"),
                                           ("k", "contributors"), ("e", "export")], default="b")
        except GoBack:
            return
        if choice is None:
            return
        from modules import analytics, branches, code_explorer, contributors, export
        try:
            if choice == "a":
                with spinner(f"Compiling analytics for {repo.full_name}…"):
                    report = analytics.gather(ctx, repo.full_name)
                analytics.render(report)
                ctx.set_result(f"analytics {repo.full_name}", "analytics", [analytics.flat_record(report)])
            elif choice == "c":
                code_explorer.explore(ctx, repo.full_name, repo.default_branch)
            elif choice == "r":
                branches.show(ctx, repo.full_name, repo.default_branch)
            elif choice == "k":
                contributors.show(ctx, repo.full_name)
            elif choice == "e":
                ctx.set_result(f"repository {repo.full_name}", "repository", [repo.to_record()])
                export.quick_export(ctx)
        except GitHubAPIError as exc:
            error(str(exc))
        except GoBack:
            pass  # back from a sub-screen -> return to this repository card


def browse_results(ctx: AppContext, repos: Sequence[Repository], title: str, show_perm: bool = False) -> None:
    """Paged result list: inspect a repository by number, export, or go back."""
    if not repos:
        info("No repositories matched.")
        pause()
        return
    page = 0
    pages = (len(repos) + PAGE_SIZE - 1) // PAGE_SIZE
    while True:
        chunk = repos[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
        console.print(repo_table(chunk, f"{title}  [muted](page {page + 1}/{pages}, {len(repos)} total)[/]",
                                 show_perm, start=page * PAGE_SIZE + 1))
        opts = ("[primary]#[/] inspect  [primary]n[/]/[primary]p[/] page  [primary]e[/] export  "
                "[primary]b[/] back")
        console.print(f"  {opts}")
        try:
            raw = ask("Command")
        except GoBack:
            return
        if raw is None or raw.lower() in ("q", "x"):
            return
        cmd = raw.lower()
        if cmd == "n" and page + 1 < pages:
            page += 1
        elif cmd == "p" and page > 0:
            page -= 1
        elif cmd == "e":
            from modules import export
            try:
                export.quick_export(ctx)
            except GoBack:
                pass
        elif cmd.isdigit() and 1 <= int(cmd) <= len(repos):
            try:
                show(ctx, repos[int(cmd) - 1].full_name)
            except GitHubAPIError as exc:
                error(str(exc))
            except GoBack:
                pass
        else:
            error("Unknown command.")


def screen(ctx: AppContext) -> None:
    header("06", "REPOSITORY INTELLIGENCE", "Full metadata dossier for any repository you can access.")
    full_name = ask_repo()
    if not full_name:
        return
    show(ctx, full_name, standalone=True)
