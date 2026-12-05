"""Read-only GitHub REST API client.

Every call goes through the official REST API and is subject to the token's
own permissions: nothing here attempts to bypass authentication, SSO or
organization restrictions. Only GET requests are issued.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

import requests

from config.settings import API_URL, REQUEST_TIMEOUT, USER_AGENT
from core.api_monitor import ApiMonitor
from core.models import (Branch, ContentItem, Contributor, Organization,
                         Repository, UserProfile)
from utils.logger import get_logger

log = get_logger("github")


class GitHubAPIError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class AuthenticationError(GitHubAPIError):
    pass


class PermissionDeniedError(GitHubAPIError):
    pass


class NotFoundError(GitHubAPIError):
    pass


class RateLimitError(GitHubAPIError):
    def __init__(self, reset_epoch: int | None, authenticated: bool):
        self.reset_epoch = reset_epoch or 0
        when = ""
        if self.reset_epoch:
            wait = max(0, int(self.reset_epoch - time.time()))
            when = f" Resets at {datetime.fromtimestamp(self.reset_epoch):%H:%M:%S} (~{wait // 60}m {wait % 60}s)."
        hint = "" if authenticated else " Configure a token in SYSTEM CONFIGURATION for a higher limit."
        super().__init__(f"GitHub API rate limit exceeded.{when}{hint}", 403)


def _repo_path(full_name: str) -> str:
    owner, _, name = full_name.partition("/")
    return f"/repos/{quote(owner)}/{quote(name)}"


class GitHubClient:
    def __init__(self, token: str | None = None, base_url: str = API_URL,
                 timeout: int = REQUEST_TIMEOUT, session: requests.Session | None = None,
                 monitor: ApiMonitor | None = None):
        self._token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        })
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        self.last_rate: dict[str, Any] = {}
        self.last_scopes: str | None = None
        self.request_count = 0
        self.monitor = monitor or ApiMonitor()

    def __repr__(self) -> str:  # never leak the token through repr()
        return f"<GitHubClient authenticated={self.authenticated}>"

    @property
    def authenticated(self) -> bool:
        return bool(self._token)

    # ------------------------------------------------------------ transport
    def _track(self, resp: requests.Response) -> None:
        h = resp.headers
        if "X-RateLimit-Limit" in h:
            self.last_rate = {
                "resource": h.get("X-RateLimit-Resource", "core"),
                "limit": int(h.get("X-RateLimit-Limit", 0)),
                "remaining": int(h.get("X-RateLimit-Remaining", 0)),
                "reset": int(h.get("X-RateLimit-Reset", 0)),
            }
        if "X-OAuth-Scopes" in h:
            self.last_scopes = h.get("X-OAuth-Scopes")

    def request(self, path: str, params: dict | None = None) -> requests.Response:
        url = path if path.startswith("http") else self.base_url + path
        resp = None
        short = url.replace(self.base_url, "").split("?")[0] or "/"
        for attempt in range(2):
            t0 = time.perf_counter()
            try:
                resp = self.session.request("GET", url, params=params, timeout=self.timeout)
            except requests.Timeout as exc:
                self.monitor.record(short, None, int((time.perf_counter() - t0) * 1000), "timeout")
                raise GitHubAPIError("Request to GitHub timed out. Check your connection.") from exc
            except requests.RequestException as exc:
                self.monitor.record(short, None, int((time.perf_counter() - t0) * 1000), "network error")
                raise GitHubAPIError("Cannot reach the GitHub API. Check your network connection.") from exc
            elapsed = int((time.perf_counter() - t0) * 1000)
            self.request_count += 1
            self._track(resp)
            self.monitor.record(short, resp.status_code, elapsed,
                                f"HTTP {resp.status_code}" if resp.status_code >= 400 else None)
            log.info("GET %s -> %s", url.split("?")[0], resp.status_code)
            retry_after = resp.headers.get("Retry-After")
            if resp.status_code in (403, 429) and retry_after and attempt == 0:
                try:
                    delay = int(retry_after)
                except ValueError:
                    delay = 99
                if delay <= 10:  # secondary rate limit: wait briefly and retry once
                    time.sleep(delay)
                    continue
            break
        assert resp is not None
        if resp.status_code >= 400:
            self._raise(resp)
        return resp

    def _raise(self, resp: requests.Response) -> None:
        status = resp.status_code
        try:
            data = resp.json()
            msg = data.get("message", "") if isinstance(data, dict) else ""
            errors = data.get("errors") if isinstance(data, dict) else None
            if errors and isinstance(errors, list) and isinstance(errors[0], dict) and errors[0].get("message"):
                msg = f"{msg}: {errors[0]['message']}"
        except ValueError:
            msg = resp.text[:200]
        if status == 401:
            raise AuthenticationError("Authentication failed — the token is invalid, expired or revoked.", status)
        if status in (403, 429):
            if resp.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in msg.lower():
                reset = resp.headers.get("X-RateLimit-Reset")
                raise RateLimitError(int(reset) if reset and reset.isdigit() else None, self.authenticated)
            raise PermissionDeniedError(f"Access denied by GitHub: {msg or 'insufficient permission'}", status)
        if status == 404:
            raise NotFoundError("Not found — or not accessible with the current credentials.", status)
        if status == 422:
            raise GitHubAPIError(f"Invalid request: {msg}", status)
        raise GitHubAPIError(f"GitHub API error {status}: {msg or resp.reason}", status)

    @staticmethod
    def _json(resp: requests.Response) -> Any:
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def get(self, path: str, params: dict | None = None) -> Any:
        return self._json(self.request(path, params))

    def paginate(self, path: str, params: dict | None = None, limit: int | None = None) -> list[Any]:
        params = dict(params or {})
        params.setdefault("per_page", 100)
        url: str | None = path
        out: list[Any] = []
        page = 0
        while url:
            resp = self.request(url, params)
            data = self._json(resp) or []
            out.extend(data)
            page += 1
            url = resp.links.get("next", {}).get("url")
            self.monitor.record_page(path, page, len(data), bool(url))
            if limit and len(out) >= limit:
                return out[:limit]
            params = None  # the "next" link already carries the query string
        return out

    def _search(self, endpoint: str, query: str, limit: int, sort: str | None = None,
                order: str = "desc", offset: int = 0) -> tuple[list[dict], int, bool]:
        """Up to `limit` results starting at result number `offset` (0-based).
        The Search API never serves past result 1,000."""
        offset = max(0, offset)
        if offset >= 1000:
            return [], 0, False
        limit = max(1, min(limit, 1000 - offset))
        per_page = min(100, limit) if offset == 0 else 100
        page, skip = offset // per_page + 1, offset % per_page
        items: list[dict] = []
        total, incomplete = 0, False
        while len(items) < skip + limit:
            params: dict[str, Any] = {"q": query, "per_page": per_page, "page": page}
            if sort:
                params["sort"] = sort
                params["order"] = order
            data = self.get(endpoint, params) or {}
            total = data.get("total_count", 0)
            incomplete = incomplete or bool(data.get("incomplete_results"))
            batch = data.get("items", [])
            items.extend(batch)
            self.monitor.record_page(endpoint, page, len(batch), len(batch) == per_page and len(items) < total)
            if len(batch) < per_page or page * per_page >= 1000:
                break
            page += 1
        return items[skip:skip + limit], total, incomplete

    # ------------------------------------------------------------- endpoints
    def rate_limit(self) -> dict[str, Any]:
        return self.get("/rate_limit") or {}

    def get_authenticated_user(self) -> UserProfile:
        return UserProfile.model_validate(self.get("/user"))

    def search_repositories(self, query: str, sort: str | None = None, order: str = "desc",
                            limit: int = 30, offset: int = 0) -> tuple[list[Repository], int, bool]:
        items, total, incomplete = self._search("/search/repositories", query, limit, sort, order, offset)
        return [Repository.model_validate(i) for i in items], total, incomplete

    def search_users(self, query: str, limit: int = 20) -> tuple[list[dict], int]:
        items, total, _ = self._search("/search/users", query, limit)
        return items, total

    def list_accessible_repos(self, affiliation: str = "owner,collaborator,organization_member",
                              visibility: str = "all", limit: int | None = None) -> list[Repository]:
        data = self.paginate("/user/repos", {"affiliation": affiliation, "visibility": visibility,
                                             "sort": "updated"}, limit)
        return [Repository.model_validate(r) for r in data]

    def get_user(self, username: str) -> UserProfile:
        return UserProfile.model_validate(self.get(f"/users/{quote(username)}"))

    def list_user_repos(self, username: str, limit: int | None = 100) -> list[Repository]:
        data = self.paginate(f"/users/{quote(username)}/repos", {"sort": "pushed", "type": "owner"}, limit)
        return [Repository.model_validate(r) for r in data]

    def list_user_orgs(self, username: str) -> list[dict]:
        return self.paginate(f"/users/{quote(username)}/orgs", limit=100)

    def list_my_orgs(self) -> list[dict]:
        return self.paginate("/user/orgs", limit=200)

    def get_org(self, org: str) -> Organization:
        return Organization.model_validate(self.get(f"/orgs/{quote(org)}"))

    def list_org_repos(self, org: str, repo_type: str = "all", limit: int | None = None) -> list[Repository]:
        data = self.paginate(f"/orgs/{quote(org)}/repos", {"type": repo_type, "sort": "pushed"}, limit)
        return [Repository.model_validate(r) for r in data]

    def get_repo(self, full_name: str) -> Repository:
        return Repository.model_validate(self.get(_repo_path(full_name)))

    def get_contents(self, full_name: str, path: str = "", ref: str | None = None) -> Any:
        params = {"ref": ref} if ref else None
        clean = "/".join(quote(p) for p in path.strip("/").split("/") if p)
        return self.get(f"{_repo_path(full_name)}/contents/{clean}", params)

    def list_dir(self, full_name: str, path: str = "", ref: str | None = None) -> list[ContentItem]:
        data = self.get_contents(full_name, path, ref)
        if not isinstance(data, list):
            raise GitHubAPIError(f"'{path}' is a file, not a directory.")
        return [ContentItem.model_validate(i) for i in data]

    def get_readme(self, full_name: str, ref: str | None = None) -> dict:
        return self.get(f"{_repo_path(full_name)}/readme", {"ref": ref} if ref else None)

    def get_tree(self, full_name: str, ref: str) -> dict:
        return self.get(f"{_repo_path(full_name)}/git/trees/{quote(ref, safe='')}", {"recursive": "1"}) or {}

    def list_branches(self, full_name: str, limit: int | None = 300) -> list[Branch]:
        return [Branch.model_validate(b) for b in self.paginate(f"{_repo_path(full_name)}/branches", limit=limit)]

    def list_contributors(self, full_name: str, limit: int | None = 100, anon: bool = False) -> list[Contributor]:
        params = {"anon": "1"} if anon else None
        return [Contributor.model_validate(c)
                for c in self.paginate(f"{_repo_path(full_name)}/contributors", params, limit)]

    # ----------------------------------------------------- analytics extras
    def get_languages(self, full_name: str) -> dict[str, int]:
        return self.get(f"{_repo_path(full_name)}/languages") or {}

    def list_commits(self, full_name: str, limit: int = 100, ref: str | None = None) -> list[dict]:
        params = {"sha": ref} if ref else None
        return self.paginate(f"{_repo_path(full_name)}/commits", params, limit)

    def compare(self, full_name: str, base: str, head: str) -> dict:
        spec = f"{quote(base, safe='')}...{quote(head, safe='')}"
        return self.get(f"{_repo_path(full_name)}/compare/{spec}", {"per_page": 1}) or {}

    def list_org_public_members(self, org: str, limit: int = 100) -> list[dict]:
        return self.paginate(f"/orgs/{quote(org)}/public_members", limit=limit)

    def probe(self, path: str, params: dict | None = None) -> tuple[bool, int | None, str]:
        """Try a read-only endpoint and report whether the current credentials may use it."""
        try:
            self.request(path, params)
            return True, 200, "allowed"
        except GitHubAPIError as exc:
            return False, exc.status, str(exc)
