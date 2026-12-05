"""Shared application state passed to every module screen."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from config.settings import (DB_PATH, INVENTORY_CAP, REPO_CACHE_TTL, AppSettings,
                             ensure_dirs)
from core.authentication import AuthManager, ResolvedToken
from core.database import Database
from core.api_monitor import ApiMonitor
from core.github_client import AuthenticationError, GitHubAPIError, GitHubClient
from core.models import Repository, UserProfile


@dataclass
class ResultSet:
    label: str
    kind: str
    records: list[dict[str, Any]]


@dataclass
class AppContext:
    db: Database
    auth: AuthManager
    settings: AppSettings
    monitor: ApiMonitor = field(default_factory=ApiMonitor)
    client: GitHubClient = field(default_factory=GitHubClient)
    resolved: ResolvedToken = field(default_factory=lambda: ResolvedToken(None, "GUEST"))
    user: UserProfile | None = None
    auth_error: str | None = None
    last_result: ResultSet | None = None
    started_at: float = field(default_factory=time.time)
    _repo_cache: list[Repository] | None = None
    _repo_cache_at: float = 0.0
    _repo_cache_capped: bool = False

    @classmethod
    def create(cls, db_path=DB_PATH) -> "AppContext":
        ensure_dirs()
        db = Database(db_path)
        settings = AppSettings.model_validate(db.get_setting("app", {}) or {})
        ctx = cls(db=db, auth=AuthManager(db), settings=settings)
        ctx.connect()
        return ctx

    # ------------------------------------------------------------ session
    def connect(self) -> None:
        """(Re)build the API client from the current token source."""
        self.resolved = self.auth.resolve()
        self.client = GitHubClient(token=self.resolved.token, monitor=self.monitor)
        self.user = None
        self.auth_error = self.resolved.error
        self.invalidate_cache()
        if self.resolved.token:
            try:
                self.user = self.client.get_authenticated_user()
            except AuthenticationError as exc:
                self.auth_error = str(exc)
            except GitHubAPIError as exc:
                self.auth_error = f"Could not verify token: {exc}"

    @property
    def authenticated(self) -> bool:
        return self.user is not None

    @property
    def username(self) -> str | None:
        return self.user.login if self.user else None

    def save_settings(self) -> None:
        self.db.set_setting("app", self.settings.model_dump())

    # ----------------------------------------------------- repo inventory
    def invalidate_cache(self) -> None:
        self._repo_cache = None
        self._repo_cache_at = 0.0
        self._repo_cache_capped = False

    def accessible_repos(self, force: bool = False) -> list[Repository]:
        """All repositories the token can see (owned, collaborator, organization)."""
        if not self.authenticated:
            return []
        fresh = time.time() - self._repo_cache_at < REPO_CACHE_TTL
        if self._repo_cache is None or force or not fresh:
            repos = self.client.list_accessible_repos(limit=INVENTORY_CAP)
            self.db.record_repos([r.to_record() for r in repos])
            self._repo_cache = repos
            self._repo_cache_capped = len(repos) >= INVENTORY_CAP
            self._repo_cache_at = time.time()
        return self._repo_cache

    @property
    def inventory_capped(self) -> bool:
        return self._repo_cache_capped

    # ------------------------------------------------------ results/history
    def set_result(self, label: str, kind: str, records: list[dict[str, Any]], module: str = "",
                   query: str = "") -> None:
        self.last_result = ResultSet(label, kind, records)
        if module:
            self.db.add_history(module, query or label, len(records))
        # every repository the API actually returned feeds the dashboard statistics
        self.db.record_repos([r for r in records if "visibility" in r and "full_name" in r])
