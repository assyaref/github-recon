"""MODULE 12 — AUTHENTICATION CENTER: tokens, validation, permissions, profiles."""
from __future__ import annotations

import time

from rich.table import Table

from config.settings import env_token
from core.context import AppContext
from core.github_client import GitHubAPIError
from core.security import STORAGE_BACKEND, mask_token, token_kind
from ui.components import (GoBack, ask, confirm, console, data_table, error, header, info, kv_panel, ok, pause,
                           spinner, warn)
from ui.menu import select_menu
from utils.validators import validate_profile_name, validate_token_format

MENU = [
    ("01", "CONFIGURE / ADD TOKEN PROFILE"),
    ("02", "VALIDATE ACTIVE TOKEN"),
    ("03", "CHECK TOKEN PERMISSIONS"),
    ("04", "LIST ACCOUNT PROFILES"),
    ("05", "SWITCH ACTIVE ACCOUNT"),
    ("06", "REMOVE PROFILE"),
    ("07", "SIGN OUT (GUEST MODE)"),
    ("00", "BACK"),
]

# Read-only capability probes: (label, endpoint, params, what it unlocks)
PROBES = [
    ("Authenticated user", "/user", None, "identity, dashboard"),
    ("Private repositories", "/user/repos", {"visibility": "private", "per_page": 1}, "PRIVATE SEARCH"),
    ("Organization membership", "/user/orgs", {"per_page": 1}, "ORG EXPLORER (my orgs)"),
    ("Search API", "/search/repositories", {"q": "is:public stars:>100000", "per_page": 1}, "GLOBAL SEARCH"),
]


def profiles_table(ctx: AppContext) -> Table:
    t = data_table("ACCOUNT PROFILES", expand=False)
    t.add_column("PROFILE", style="cyan")
    t.add_column("GITHUB USER", style="value")
    t.add_column("STATUS")
    t.add_column("CREATED (UTC)", style="muted")
    for p in ctx.auth.profiles():
        t.add_row(p["name"], p["username"] or "—", "[primary]● ACTIVE[/]" if p["active"] else "[muted]○[/]",
                  p["created_at"])
    return t


def add_profile(ctx: AppContext) -> None:
    info("Create a token at https://github.com/settings/tokens")
    info("Classic PAT → scopes [primary]repo[/] (private repositories) and [primary]read:org[/] (organizations).")
    info("Fine-grained PAT → choose repositories, permissions [primary]Metadata: Read[/] + [primary]Contents: Read[/].")
    info(f"Tokens are encrypted at rest with {STORAGE_BACKEND} and never displayed in full.")
    name = ask("Profile name", default="default", validator=validate_profile_name,
               error_msg="1-32 chars: letters, digits, - or _")
    if not name:
        return
    token = ask("GitHub token (hidden input)", password=True, required=True)
    if not token:
        return
    if not validate_token_format(token):
        warn("Token format not recognized — GitHub will decide whether it is valid.")
    try:
        with spinner("Validating token with GitHub…"):
            user = ctx.auth.add_profile(name, token)
    except GitHubAPIError as exc:
        error(f"Token rejected: {exc}")
        return
    except ValueError as exc:
        error(str(exc))
        return
    ok(f"Profile '{name}' saved and activated → [primary]{user.login}[/] ({token_kind(token)}, {mask_token(token)})")
    if env_token():
        warn("GITHUB_TOKEN/GH_TOKEN in the environment or .env takes priority over saved profiles.")
    with spinner("Re-establishing uplink…"):
        ctx.connect()


def validate_active(ctx: AppContext) -> None:
    tok = ctx.resolved.token
    if not tok:
        warn("No token configured — running in guest mode (60 requests/hour, public data only).")
        return
    t0 = time.perf_counter()
    with spinner("Validating active token…"):
        try:
            user = ctx.client.get_authenticated_user()
            valid, err = True, None
        except GitHubAPIError as exc:
            user, valid, err = None, False, str(exc)
        rate = ctx.client.last_rate
    console.print(kv_panel("TOKEN VALIDATION", [
        ("RESULT", "[ok]VALID[/]" if valid else f"[danger]INVALID[/] — {err}"),
        ("TOKEN", f"{mask_token(tok)}  ({token_kind(tok)})"),
        ("SOURCE", ctx.resolved.source + (f" · profile {ctx.resolved.profile}" if ctx.resolved.profile else "")),
        ("AUTHENTICATED AS", user.login if user else "—"),
        ("NAME", (user.name if user else None) or "—"),
        ("OWNED PRIVATE REPOS", user.owned_private_repos if user and user.owned_private_repos is not None else "—"),
        ("TOTAL PRIVATE REPOS", user.total_private_repos if user and user.total_private_repos is not None else "—"),
        ("CORE QUOTA", f"{rate.get('remaining', '?')}/{rate.get('limit', '?')}" if rate else "—"),
        ("RESPONSE TIME", f"{int((time.perf_counter() - t0) * 1000)} ms"),
    ]))


def check_permissions(ctx: AppContext) -> list[dict]:
    results = []
    for label, path, params, unlocks in PROBES:
        allowed, status, msg = ctx.client.probe(path, params)
        results.append({"capability": label, "allowed": allowed, "status": status, "unlocks": unlocks,
                        "detail": "" if allowed else msg})
    return results


def permissions_screen(ctx: AppContext) -> None:
    if not ctx.resolved.token:
        warn("Guest mode: only public, unauthenticated endpoints are available.")
    with spinner("Probing read-only capabilities…"):
        results = check_permissions(ctx)
    t = data_table("TOKEN CAPABILITIES (read-only probes)")
    t.add_column("CAPABILITY", style="cyan")
    t.add_column("STATUS")
    t.add_column("UNLOCKS", style="label")
    t.add_column("DETAIL", style="muted", overflow="fold")
    for r in results:
        t.add_row(r["capability"], "[ok]● ALLOWED[/]" if r["allowed"] else f"[danger]● DENIED ({r['status']})[/]",
                  r["unlocks"], r["detail"])
    console.print(t)
    scopes = ctx.client.last_scopes
    if scopes is not None:
        info(f"Classic token OAuth scopes: [primary]{scopes or '(none)'}[/]")
    elif ctx.resolved.token:
        info("Fine-grained tokens do not report scopes; capabilities above were tested directly.")
    info("Private repositories of other accounts are never visible unless GitHub has granted this token access.")


def screen(ctx: AppContext) -> None:
    while True:
        console.clear()
        header("12", "AUTHENTICATION CENTER", "GitHub token management · multiple accounts · secure storage")
        who = ctx.username or "guest"
        console.print(f"[muted]active:[/] [primary]{who}[/]  [muted]source:[/] [cyan]{ctx.resolved.source}[/]  "
                      f"[muted]token:[/] [value]{mask_token(ctx.resolved.token)}[/]")
        if ctx.auth_error:
            error(ctx.auth_error)
        code = select_menu(MENU, "AUTHENTICATION", columns=2)
        if code == "00":
            return
        try:
            if code == "01":
                add_profile(ctx)
            elif code == "02":
                validate_active(ctx)
            elif code == "03":
                permissions_screen(ctx)
            elif code == "04":
                if ctx.auth.profiles():
                    console.print(profiles_table(ctx))
                else:
                    warn("No saved profiles.")
                if env_token():
                    info("An environment token (GITHUB_TOKEN/GH_TOKEN) is active and overrides profiles.")
            elif code in ("05", "06"):
                profiles = ctx.auth.profiles()
                if not profiles:
                    warn("No saved profiles.")
                else:
                    console.print(profiles_table(ctx))
                    names = [p["name"] for p in profiles]
                    name = ask("Profile name", validator=lambda v: v in names,
                               error_msg=f"Choose one of: {', '.join(names)}")
                    if name and code == "05":
                        ctx.auth.switch(name)
                        with spinner("Re-establishing uplink…"):
                            ctx.connect()
                        ok(f"Active account: {name} → {ctx.username or 'authentication failed'}")
                    elif name and confirm(f"Permanently remove profile '{name}' and its encrypted token?", False):
                        ctx.auth.remove(name)
                        ctx.connect()
                        ok(f"Profile '{name}' removed.")
            elif code == "07":
                ctx.auth.sign_out()
                ctx.connect()
                if env_token():
                    warn("Profiles signed out, but the environment token is still in use.")
                else:
                    ok("Signed out — guest mode (public data only).")
        except GoBack:
            continue  # back to the authentication menu
        except GitHubAPIError as exc:
            error(str(exc))
        pause("Press ENTER to continue")
