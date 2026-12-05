"""MODULE 01 — GLOBAL REPOSITORY SEARCH (primary feature).

Searches repositories owned by anyone through the GitHub Search API. Public
results work without a token; authenticated searches also include private
repositories the token is *already* allowed to read — GitHub never returns
other people's private repositories, and this tool does not try to.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.context import AppContext
from core.models import Repository
from modules.repository import browse_results
from ui.components import (GoBack, ask, ask_choice, ask_int, console, error, header, info, pause, spinner, warn)
from utils.helpers import parse_iso
from utils.validators import (parse_repo, sanitize_query, validate_date, validate_language,
                              validate_username)

SORTS = {"1": None, "2": "stars", "3": "forks", "4": "updated", "5": "created"}
SORT_LABELS = {None: "best match", "stars": "most stars", "forks": "most forks",
               "updated": "recently updated", "created": "recently created"}
FIELDS = {"1": None, "2": "name", "3": "description", "4": "name,description", "5": "readme", "6": "topics"}
API_SORTS = {"stars", "forks", "updated", "help-wanted-issues"}


@dataclass
class SearchCriteria:
    keyword: str = ""
    in_fields: str | None = None          # name | description | readme | topics | "name,description"
    language: str | None = None
    topics: list[str] = field(default_factory=list)
    user: str | None = None
    org: str | None = None
    min_stars: int | None = None
    min_forks: int | None = None
    created_after: str | None = None      # YYYY-MM-DD
    pushed_after: str | None = None       # YYYY-MM-DD ("last updated")
    license: str | None = None            # SPDX-ish key, e.g. mit, apache-2.0
    visibility: str | None = "public"     # public | private | None (= everything the token may see)
    archived: bool | None = None
    sort: str | None = None               # None | stars | forks | updated | created
    order: str = "desc"
    # backwards-compatible alias used by older callers
    owner: str | None = None
    updated_after: str | None = None


def _qual(name: str, value: str) -> str:
    value = value.strip()
    return f'{name}:"{value}"' if " " in value else f"{name}:{value}"


def build_query(c: SearchCriteria) -> str:
    parts: list[str] = []
    kw = sanitize_query(c.keyword)
    if kw:
        parts.append(kw)
    if c.in_fields:
        parts.append(f"in:{c.in_fields}")
    if c.language:
        parts.append(_qual("language", c.language))
    for t in c.topics:
        if t.strip():
            parts.append(_qual("topic", t.lower()))
    user = c.user or c.owner
    if user:
        parts.append(f"user:{user}")
    if c.org:
        parts.append(f"org:{c.org}")
    if c.min_stars is not None:
        parts.append(f"stars:>={c.min_stars}")
    if c.min_forks is not None:
        parts.append(f"forks:>={c.min_forks}")
    if c.created_after:
        parts.append(f"created:>={c.created_after}")
    pushed = c.pushed_after or c.updated_after
    if pushed:
        parts.append(f"pushed:>={pushed}")
    if c.license:
        parts.append(f"license:{c.license.strip().lower()}")
    if c.archived is False:
        parts.append("archived:false")
    if c.visibility in ("public", "private") and f"is:{c.visibility}" not in kw:
        parts.append(f"is:{c.visibility}")
    return " ".join(parts)


def has_search_term(c: SearchCriteria) -> bool:
    return any([sanitize_query(c.keyword), c.language, c.topics, c.user, c.owner, c.org,
                c.min_stars is not None, c.min_forks is not None, c.created_after, c.pushed_after,
                c.updated_after, c.license])


def sort_locally(repos: list[Repository], sort: str | None, order: str = "desc") -> list[Repository]:
    """The Search API cannot sort by creation date; sort the fetched page set client-side."""
    if sort != "created":
        return repos
    return sorted(repos, key=lambda r: parse_iso(r.created_at).timestamp() if parse_iso(r.created_at) else 0,
                  reverse=(order == "desc"))


def search(ctx: AppContext, c: SearchCriteria, limit: int) -> tuple[list[Repository], int, bool, str]:
    q = build_query(c)
    api_sort = c.sort if c.sort in API_SORTS else None
    repos, total, incomplete = ctx.client.search_repositories(q, sort=api_sort, order=c.order, limit=limit)
    return sort_locally(repos, c.sort, c.order), total, incomplete, q


def looks_like_repo_url(text: str) -> bool:
    t = text.strip().lower()
    return "github.com/" in t or t.startswith("git@github.com:")


# ---------------------------------------------------------------- prompts
def _split_topics(raw: str | None) -> list[str]:
    return [t.strip() for t in (raw or "").replace(";", ",").split(",") if t.strip()]


def collect_criteria(ctx: AppContext, default_limit: int, allow_visibility: bool = True,
                     allow_owner: bool = True) -> tuple[SearchCriteria, int] | None:
    c = SearchCriteria(visibility="public")
    console.print("[muted]ENTER skips a field. GitHub qualifiers (stars:>100, language:Go, topic:ai …) "
                  "may also be typed straight into the keyword.[/]")
    c.keyword = ask("Keyword / repository name") or ""
    fsel = ask_choice("Match in", [("1", "all"), ("2", "name"), ("3", "description"), ("4", "name+desc"),
                                   ("5", "readme"), ("6", "topics")], default="1")
    c.in_fields = FIELDS.get(fsel or "1")
    c.language = ask("Programming language", validator=validate_language, error_msg="Invalid language name.")
    c.topics = _split_topics(ask("Topics (comma separated)"))
    if allow_owner:
        c.user = ask("Owner username", validator=validate_username, error_msg="Invalid GitHub username.")
        c.org = ask("Organization", validator=validate_username, error_msg="Invalid organization name.")
    c.min_stars = ask_int("Minimum stars", None, 0, 10_000_000)
    c.min_forks = ask_int("Minimum forks", None, 0, 10_000_000)
    c.created_after = ask("Created after (YYYY-MM-DD)", validator=validate_date, error_msg="Use YYYY-MM-DD.")
    c.pushed_after = ask("Updated after (YYYY-MM-DD)", validator=validate_date, error_msg="Use YYYY-MM-DD.")
    c.license = ask("License key (mit, apache-2.0, gpl-3.0 …)")
    if allow_visibility:
        vsel = ask_choice("Visibility", [("1", "public"), ("2", "private (authorized)"),
                                         ("3", "all accessible")], default="1" if not ctx.authenticated else "3")
        c.visibility = {"1": "public", "2": "private", "3": None}.get(vsel or "1", "public")
        if c.visibility == "private" and not ctx.authenticated:
            error("Private search requires authentication (AUTHENTICATION CENTER, menu 12).")
            return None
    sort = ask_choice("Sort by", [("1", "best match"), ("2", "stars"), ("3", "forks"), ("4", "updated"),
                                  ("5", "created")], default="1")
    c.sort = SORTS.get(sort or "1")
    if not has_search_term(c):
        warn("Enter a keyword or at least one filter.")
        return None
    limit = ask_int("Max results (≤1000)", default_limit, 1, 1000) or default_limit
    return c, limit


def run_search(ctx: AppContext, c: SearchCriteria, limit: int, module: str, title: str) -> None:
    with spinner("Scanning global repository index…"):
        repos, total, incomplete, q = search(ctx, c, limit)
    console.print(f"[muted]query:[/] [cyan]{q}[/]  [muted]sort:[/] [purple]{SORT_LABELS.get(c.sort)}[/]  "
                  f"[muted]matches:[/] [primary]{total:,}[/]  [muted]fetched:[/] [primary]{len(repos)}[/]")
    if c.sort == "created":
        info("GitHub's Search API cannot sort by creation date; the fetched results were sorted locally.")
    if total > 1000 and limit >= 1000:
        info("The Search API exposes at most 1,000 results per query — add filters to narrow it down.")
    if incomplete:
        warn("GitHub returned incomplete results (the search timed out server-side).")
    ctx.set_result(f"{module.replace('_', ' ')}: {q}", "repositories", [r.to_record() for r in repos],
                   module=module, query=q)
    api_sort = c.sort if c.sort in API_SORTS else None
    step = max(ctx.settings.max_results, 25)

    def load_more(offset: int) -> list[Repository]:
        more, _, _ = ctx.client.search_repositories(q, sort=api_sort, order=c.order, limit=step, offset=offset)
        return more

    browse_results(ctx, repos, title, show_perm=ctx.authenticated and c.visibility != "public",
                   total=total, load_more=load_more)


def quick_search(ctx: AppContext, keyword: str, visibility: str | None, module: str, title: str) -> None:
    """Keyword in, repositories out — no further questions."""
    if looks_like_repo_url(keyword):
        from modules.repository import show
        try:
            show(ctx, parse_repo(keyword))
        except ValueError as exc:
            error(str(exc))
            pause()
        return
    run_search(ctx, SearchCriteria(keyword=keyword, visibility=visibility), ctx.settings.max_results, module, title)


def keyword_loop(ctx: AppContext, visibility: str | None, module: str, title: str,
                 allow_visibility: bool) -> None:
    """Type a keyword → results appear. ENTER = back, '+' = advanced filters."""
    console.print("[muted]Type a keyword and press ENTER — results appear immediately.  "
                  "[primary]+[/] = advanced filters  ·  [primary]b[/] = back to menu[/]")
    while True:
        kw = ask("Keyword")  # 'b' raises GoBack -> main menu
        if not kw:
            return
        try:
            _one_search(ctx, kw, visibility, module, title, allow_visibility)
        except GoBack:
            pass  # back from results / filters -> new keyword
        console.print()


def _one_search(ctx: AppContext, kw: str, visibility: str | None, module: str, title: str,
                allow_visibility: bool) -> None:
    if kw == "+":
        got = collect_criteria(ctx, ctx.settings.max_results, allow_visibility=allow_visibility)
        if got:
            if not allow_visibility:
                got[0].visibility = visibility
            run_search(ctx, got[0], got[1], module, title)
    else:
        quick_search(ctx, kw, visibility, module, title)


def screen(ctx: AppContext) -> None:
    header("01", "GLOBAL REPOSITORY SEARCH",
           "Keyword, owner/repo or GitHub URL. Private results only if your token is already authorized.")
    keyword_loop(ctx, None, "global_search", "GLOBAL SEARCH RESULTS", allow_visibility=True)
