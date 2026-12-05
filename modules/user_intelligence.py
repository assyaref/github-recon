"""MODULE 04 — USER INTELLIGENCE (public profile data only)."""
from __future__ import annotations

from rich.table import Table
from rich.text import Text

from core.context import AppContext
from core.github_client import GitHubAPIError, NotFoundError
from core.models import Repository, UserProfile
from modules.repository import browse_results
from ui.components import (ask, ask_choice, console, error, header, kv_panel, pause, spinner)
from utils.helpers import fmt_date, human_number, time_ago
from utils.validators import sanitize_query, validate_username


def profile_rows(u: UserProfile, orgs: list[dict]) -> list[tuple[str, object]]:
    return [
        ("USERNAME", Text(u.login, style="primary")),
        ("NAME", u.name or "—"),
        ("ACCOUNT TYPE", u.type),
        ("BIO", u.bio or "—"),
        ("COMPANY", u.company or "—"),
        ("LOCATION", u.location or "—"),
        ("WEBSITE", u.blog or "—"),
        ("PUBLIC EMAIL", u.email or "—"),
        ("FOLLOWERS", human_number(u.followers)),
        ("FOLLOWING", human_number(u.following)),
        ("PUBLIC REPOS", human_number(u.public_repos)),
        ("PUBLIC GISTS", human_number(u.public_gists)),
        ("ORGANIZATIONS", ", ".join(o.get("login", "") for o in orgs) or "— (none visible)"),
        ("JOINED", f"{fmt_date(u.created_at)}  ({time_ago(u.created_at)})"),
        ("PROFILE URL", u.html_url),
        ("AVATAR", u.avatar_url or "—"),
    ]


def language_breakdown(repos: list[Repository]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for r in repos:
        if r.language:
            counts[r.language] = counts.get(r.language, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def gather(ctx: AppContext, username: str) -> tuple[UserProfile, list[dict], list[Repository]]:
    user = ctx.client.get_user(username)
    is_me = ctx.username and ctx.username.lower() == user.login.lower()
    # /user/orgs also lists private memberships, but only for the authenticated user themself.
    orgs = ctx.client.list_my_orgs() if is_me else ctx.client.list_user_orgs(user.login)
    repos = ctx.client.list_user_repos(user.login, limit=100)
    repos.sort(key=lambda r: r.stargazers_count, reverse=True)
    return user, orgs, repos


def show_profile(ctx: AppContext, username: str) -> None:
    with spinner(f"Compiling public profile for {username}…"):
        user, orgs, repos = gather(ctx, username)
    console.print(kv_panel(f"USER INTELLIGENCE // {user.login}", profile_rows(user, orgs)))
    langs = language_breakdown(repos)
    if langs:
        console.print(kv_panel("LANGUAGE FOOTPRINT (public repos)",
                               [(k, f"{v} repo{'s' if v > 1 else ''}") for k, v in langs[:8]]))
    record = user.model_dump() | {"organizations": ", ".join(o.get("login", "") for o in orgs)}
    ctx.set_result(f"user {user.login}", "user", [record], module="user_intelligence", query=user.login)
    if repos and ask_choice("Browse their public repositories?", [("y", "yes"), ("n", "no")], default="y") == "y":
        ctx.set_result(f"repositories of {user.login}", "repositories", [r.to_record() for r in repos])
        browse_results(ctx, repos, f"REPOSITORIES OF {user.login.upper()}")
    else:
        pause()


def search_users(ctx: AppContext, term: str) -> list[dict]:
    items, _total = ctx.client.search_users(f"{sanitize_query(term)} type:user", limit=20)
    return items


def screen(ctx: AppContext) -> None:
    header("04", "GITHUB USER INTELLIGENCE", "Public GitHub profile information. Private data is never requested.")
    mode = ask_choice("Mode", [("1", "lookup exact username"), ("2", "search users")], default="1")
    if mode is None:
        return
    if mode == "1":
        username = ask("GitHub username", validator=validate_username, error_msg="Invalid GitHub username.",
                       required=True)
        if not username:
            return
        try:
            show_profile(ctx, username)
        except NotFoundError:
            error(f"User '{username}' not found.")
            pause()
        return
    term = ask("Search term (name, login, e-mail domain…)", required=True)
    if not term:
        return
    with spinner("Searching user directory…"):
        users = search_users(ctx, term)
    if not users:
        error("No users found.")
        pause()
        return
    t = Table(box=None, header_style="primary", border_style="dgreen")
    t.add_column("#", style="muted", justify="right")
    t.add_column("USERNAME", style="cyan")
    t.add_column("PROFILE", style="muted")
    for i, u in enumerate(users, 1):
        t.add_row(str(i), u.get("login", ""), u.get("html_url", ""))
    console.print(t)
    pick = ask("Number to inspect (ENTER to go back)")
    if pick and pick.isdigit() and 1 <= int(pick) <= len(users):
        try:
            show_profile(ctx, users[int(pick) - 1]["login"])
        except GitHubAPIError as exc:
            error(str(exc))
            pause()
