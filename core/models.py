"""Pydantic models for the GitHub objects the application works with."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Owner(_Base):
    login: str
    type: str = "User"
    html_url: str = ""


class License(_Base):
    key: str | None = None
    name: str | None = None
    spdx_id: str | None = None


PERMISSION_ORDER = ("admin", "maintain", "push", "triage", "pull")


class Repository(_Base):
    id: int
    name: str
    full_name: str
    owner: Owner
    private: bool = False
    visibility: str | None = None
    description: str | None = None
    language: str | None = None
    stargazers_count: int = 0
    forks_count: int = 0
    watchers_count: int = 0
    subscribers_count: int | None = None
    open_issues_count: int = 0
    default_branch: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    pushed_at: str | None = None
    html_url: str
    clone_url: str | None = None
    ssh_url: str | None = None
    homepage: str | None = None
    license: License | None = None
    topics: list[str] = Field(default_factory=list)
    archived: bool = False
    fork: bool = False
    size: int = 0
    permissions: dict[str, bool] | None = None

    @property
    def vis(self) -> str:
        if self.visibility:
            return self.visibility
        return "private" if self.private else "public"

    @property
    def watchers(self) -> int:
        # `watchers_count` mirrors stars in the REST API; subscribers are the real watchers.
        return self.subscribers_count if self.subscribers_count is not None else self.watchers_count

    @property
    def permission_level(self) -> str:
        if not self.permissions:
            return "—"
        for level in PERMISSION_ORDER:
            if self.permissions.get(level):
                return level
        return "none"

    def to_record(self) -> dict[str, Any]:
        return {
            "full_name": self.full_name,
            "owner": self.owner.login,
            "owner_type": self.owner.type,
            "name": self.name,
            "visibility": self.vis,
            "description": self.description or "",
            "language": self.language or "",
            "stars": self.stargazers_count,
            "forks": self.forks_count,
            "watchers": self.watchers,
            "open_issues": self.open_issues_count,
            "default_branch": self.default_branch or "",
            "license": (self.license.spdx_id or self.license.name) if self.license else "",
            "topics": ", ".join(self.topics),
            "archived": self.archived,
            "fork": self.fork,
            "permission": self.permission_level,
            "created_at": self.created_at or "",
            "updated_at": self.updated_at or "",
            "pushed_at": self.pushed_at or "",
            "url": self.html_url,
            "clone_url": self.clone_url or "",
        }


class UserProfile(_Base):
    login: str
    id: int | None = None
    type: str = "User"
    name: str | None = None
    company: str | None = None
    blog: str | None = None
    location: str | None = None
    email: str | None = None
    bio: str | None = None
    twitter_username: str | None = None
    public_repos: int = 0
    public_gists: int = 0
    followers: int = 0
    following: int = 0
    created_at: str | None = None
    updated_at: str | None = None
    html_url: str = ""
    avatar_url: str = ""
    # authenticated-user only fields
    total_private_repos: int | None = None
    owned_private_repos: int | None = None


class Organization(_Base):
    login: str
    avatar_url: str = ""
    id: int | None = None
    name: str | None = None
    description: str | None = None
    blog: str | None = None
    location: str | None = None
    email: str | None = None
    public_repos: int = 0
    followers: int = 0
    created_at: str | None = None
    html_url: str = ""
    total_private_repos: int | None = None


class Branch(_Base):
    name: str
    commit: dict[str, Any] = Field(default_factory=dict)
    protected: bool = False

    @property
    def sha(self) -> str:
        return str(self.commit.get("sha", ""))


class Contributor(_Base):
    login: str | None = None
    contributions: int = 0
    html_url: str = ""
    type: str = "User"
    name: str | None = None  # anonymous contributors carry a name instead of login

    @property
    def display(self) -> str:
        return self.login or f"{self.name or 'anonymous'} (anon)"


class ContentItem(_Base):
    name: str
    path: str
    type: str
    size: int = 0
    sha: str = ""
    html_url: str | None = None
    download_url: str | None = None
