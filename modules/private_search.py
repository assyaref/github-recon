"""MODULE 02 — PRIVATE REPOSITORY SEARCH and MODULE 03 — SEARCH ALL REPOSITORIES.

Private data is only reachable through the authenticated user's own token and
permissions (GET /user/repos, authenticated search). Nothing here tries to see
repositories the token is not already allowed to read.
"""
from __future__ import annotations

from typing import Iterable, Sequence

from core.context import AppContext
from core.models import Repository
from modules.public_search import SearchCriteria, build_query
from modules.repository import browse_results
from ui.components import ask, ask_choice, ask_int, console, error, header, info, pause, spinner, warn
from utils.validators import sanitize_query

OWNERSHIP = {"1": "all", "2": "owned", "3": "organization", "4": "collaborator"}


def classify(repo: Repository, me: str) -> str:
    """owned | organization | collaborator — relative to the authenticated user."""
    if repo.owner.login.lower() == me.lower():
        return "owned"
    if repo.owner.type == "Organization":
        return "organization"
    return "collaborator"


def matches(repo: Repository, keyword: str, fields: str = "both") -> bool:
    words = [w for w in sanitize_query(keyword).lower().split(" ") if w]
    if not words:
        return True
    hay = []
    if fields in ("both", "name"):
        hay.append(repo.full_name.lower())
    if fields in ("both", "description"):
        hay.append((repo.description or "").lower())
        hay.append(" ".join(repo.topics).lower())
    text = " ".join(hay)
    return all(w in text for w in words)


def filter_repos(repos: Iterable[Repository], me: str, keyword: str = "", fields: str = "both",
                 ownership: str = "all", visibility: str = "private") -> list[Repository]:
    out = []
    for r in repos:
        if visibility == "private" and not r.private:
            continue
        if visibility == "public" and r.private:
            continue
        if ownership != "all" and classify(r, me) != ownership:
            continue
        if matches(r, keyword, fields):
            out.append(r)
    return out


def merge_unique(*groups: Sequence[Repository]) -> list[Repository]:
    seen: set[str] = set()
    out: list[Repository] = []
    for group in groups:
        for r in group:
            key = r.full_name.lower()
            if key not in seen:
                seen.add(key)
                out.append(r)
    return out


def _require_auth(ctx: AppContext) -> bool:
    if ctx.authenticated:
        return True
    error("This module needs an authenticated GitHub token.")
    info("Open [12] AUTHENTICATION CENTER → add a profile, or set GITHUB_TOKEN in .env.")
    info("Classic PAT: scope 'repo'.  Fine-grained PAT: 'Metadata: Read-only' (+ 'Contents' for code).")
    pause()
    return False


def screen(ctx: AppContext) -> None:
    header("03", "PRIVATE REPOSITORY SEARCH",
           "Private repositories your token can already access: owned, organization, collaborator, or explicitly granted to a fine-grained token.")
    if not _require_auth(ctx):
        return
    keyword = ask("Keyword (empty = list all private repos)") or ""
    fsel = ask_choice("Match in", [("1", "name+description"), ("2", "name"), ("3", "description")], default="1")
    fields = {"1": "both", "2": "name", "3": "description"}.get(fsel or "1", "both")
    osel = ask_choice("Ownership", [("1", "all"), ("2", "owned"), ("3", "organization"),
                                    ("4", "collaborator")], default="1")
    ownership = OWNERSHIP.get(osel or "1", "all")
    with spinner("Enumerating accessible private repositories…"):
        repos = ctx.accessible_repos()
    hits = filter_repos(repos, ctx.username or "", keyword, fields, ownership, "private")
    console.print(f"[muted]inventory:[/] [primary]{len(repos)}[/] accessible  ·  "
                  f"[muted]private matches:[/] [private]{len(hits)}[/]")
    if ctx.inventory_capped:
        warn("Inventory capped for rate-limit safety; very large accounts may have more repositories.")
    label = f"private search: '{keyword or '*'}' ({ownership})"
    ctx.set_result(label, "repositories", [r.to_record() | {"relation": classify(r, ctx.username or "")}
                                           for r in hits], module="private_search", query=label)
    browse_results(ctx, hits, "PRIVATE REPOSITORIES", show_perm=True)


def search_all(ctx: AppContext, keyword: str, limit: int) -> tuple[list[Repository], int]:
    """Public search + everything the token can see (private included), de-duplicated."""
    criteria = SearchCriteria(keyword=keyword, visibility=None)
    q = build_query(criteria)
    remote, total, _ = ctx.client.search_repositories(q, limit=limit)
    local: list[Repository] = []
    if ctx.authenticated:
        local = filter_repos(ctx.accessible_repos(), ctx.username or "", keyword, "both", "all", "all")
    # accessible (incl. private) matches first, then the global public index
    merged = merge_unique(local, remote)
    remote_names = {r.full_name.lower() for r in remote}
    extra = sum(1 for r in local if r.full_name.lower() not in remote_names)
    return merged[:limit], total + extra


def screen_all(ctx: AppContext) -> None:
    header("03", "SEARCH ALL REPOSITORIES",
           "Public index + every private repository your token can access, merged.")
    if not ctx.authenticated:
        warn("Guest mode: only public repositories will be searched.")
    keyword = ask("Keyword", required=True)
    if not keyword:
        return
    limit = ask_int("Max results", ctx.settings.max_results, 1, 1000) or ctx.settings.max_results
    with spinner("Correlating public index with private inventory…"):
        repos, total = search_all(ctx, keyword, limit)
    priv = sum(1 for r in repos if r.private)
    console.print(f"[muted]showing:[/] [primary]{len(repos)}[/]  ·  [public]public {len(repos) - priv}[/]  ·  "
                  f"[private]private {priv}[/]  ·  [muted]global matches ≈ {total:,}[/]")
    ctx.set_result(f"all search: {keyword}", "repositories", [r.to_record() for r in repos],
                   module="search_all", query=keyword)
    browse_results(ctx, repos, "ALL REPOSITORIES", show_perm=ctx.authenticated)
