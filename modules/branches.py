"""MODULE 08 — BRANCH INTELLIGENCE."""
from __future__ import annotations

from rich.box import SIMPLE_HEAVY
from rich.table import Table

from core.context import AppContext
from core.models import Branch
from core.github_client import GitHubAPIError
from ui.components import ask, ask_choice, console, error, header, kv_panel, pause, spinner


def analyze(branches: list[Branch], default: str | None) -> dict:
    protected = [b.name for b in branches if b.protected]
    return {
        "total": len(branches),
        "protected": len(protected),
        "protected_names": protected,
        "default": default,
        "default_present": any(b.name == default for b in branches),
    }


def order(branches: list[Branch], default: str | None) -> list[Branch]:
    """Default branch first, then protected, then alphabetical."""
    return sorted(branches, key=lambda b: (b.name != default, not b.protected, b.name.lower()))


def to_records(branches: list[Branch], default: str | None, repo: str) -> list[dict]:
    return [{"repository": repo, "branch": b.name, "default": b.name == default,
             "protected": b.protected, "commit_sha": b.sha} for b in branches]


def branch_table(branches: list[Branch], default: str | None, full_sha: bool) -> Table:
    t = Table(box=SIMPLE_HEAVY, header_style="primary", border_style="dgreen", expand=True)
    t.add_column("#", style="muted", justify="right", width=4)
    t.add_column("BRANCH", style="cyan", overflow="fold")
    t.add_column("DEFAULT", justify="center", width=9)
    t.add_column("PROTECTED", justify="center", width=11)
    t.add_column("COMMIT SHA", style="value", no_wrap=True)
    for i, b in enumerate(branches, 1):
        t.add_row(str(i), b.name,
                  "[primary]★ YES[/]" if b.name == default else "[muted]—[/]",
                  "[warn]■ YES[/]" if b.protected else "[muted]no[/]",
                  b.sha if full_sha else b.sha[:12])
    return t


def show(ctx: AppContext, repo: str, default: str | None = None) -> None:
    with spinner(f"Enumerating branches of {repo}…"):
        if default is None:
            default = ctx.client.get_repo(repo).default_branch
        branches = order(ctx.client.list_branches(repo), default)
    s = analyze(branches, default)
    console.print(f"[muted]repository:[/] [cyan]{repo}[/]  ·  [muted]branches:[/] [primary]{s['total']}[/]  ·  "
                  f"[muted]default:[/] [electric]{default}[/]  ·  [muted]protected:[/] [warn]{s['protected']}[/]")
    full = ask_choice("SHA display", [("s", "short"), ("f", "full")], default="s") == "f"
    console.print(branch_table(branches, default, full))
    ctx.set_result(f"branches of {repo}", "branches", to_records(branches, default, repo),
                   module="branches", query=repo)
    names = [b.name for b in branches]
    while len(names) > 1 and ask_choice("Compare branches?", [("y", "yes"), ("n", "no")], default="n") == "y":
        base = ask("Base branch", default=default, validator=lambda v: v in names, error_msg="Unknown branch.")
        head = ask("Head branch", validator=lambda v: v in names, error_msg="Unknown branch.", required=True)
        if not base or not head:
            break
        try:
            with spinner(f"Comparing {base}...{head}…"):
                cmp = ctx.client.compare(repo, base, head)
            console.print(kv_panel(f"BRANCH COMPARISON // {base} … {head}", comparison_rows(cmp)))
        except GitHubAPIError as exc:
            error(str(exc))
    pause()


def comparison_rows(cmp: dict) -> list[tuple[str, object]]:
    files = cmp.get("files") or []
    return [
        ("STATUS", str(cmp.get("status", "—")).upper()),
        ("HEAD AHEAD BY", f"{cmp.get('ahead_by', 0)} commits"),
        ("HEAD BEHIND BY", f"{cmp.get('behind_by', 0)} commits"),
        ("TOTAL COMMITS", cmp.get("total_commits", 0)),
        ("FILES CHANGED", f"{len(files)}{'+' if len(files) >= 300 else ''}"),
        ("ADDITIONS / DELETIONS", f"+{sum(f.get('additions', 0) for f in files)} / "
                                  f"-{sum(f.get('deletions', 0) for f in files)}"),
        ("MERGE BASE", ((cmp.get("merge_base_commit") or {}).get("sha") or "—")[:12]),
        ("COMPARE URL", cmp.get("html_url", "—")),
    ]


def screen(ctx: AppContext) -> None:
    from modules.repository import ask_repo
    header("08", "BRANCH INTELLIGENCE", "Branches, default branch, protection status and head commits.")
    repo = ask_repo()
    if repo:
        show(ctx, repo)
