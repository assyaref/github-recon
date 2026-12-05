"""Shared fixtures: an offline fake of the GitHub REST API."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# keep test runs away from the real data directory
os.environ.setdefault("RECON_DATA_DIR", tempfile.mkdtemp(prefix="recon-test-"))
os.environ.pop("GITHUB_TOKEN", None)
os.environ.pop("GH_TOKEN", None)

from requests.structures import CaseInsensitiveDict  # noqa: E402

from core.authentication import AuthManager  # noqa: E402
from core.context import AppContext  # noqa: E402
from core.database import Database  # noqa: E402
from core.github_client import GitHubClient  # noqa: E402
from config.settings import AppSettings  # noqa: E402


class FakeResponse:
    def __init__(self, status: int = 200, body: Any = None, headers: dict | None = None,
                 links: dict | None = None):
        self.status_code = status
        self._body = body
        self.headers = CaseInsensitiveDict(headers or {})
        self.links = links or {}
        self.content = b"" if body is None else json.dumps(body).encode()
        self.text = self.content.decode()
        self.reason = "reason"

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeSession:
    """Maps a URL path (without host/query) to a FakeResponse or a callable(params)."""

    def __init__(self, routes: dict[str, Any] | None = None):
        self.routes = routes or {}
        self.headers: dict[str, str] = {}
        self.calls: list[tuple[str, dict | None]] = []

    def request(self, method, url, params=None, timeout=None):
        assert method == "GET", "client must be read-only"
        path = url.split("api.github.com", 1)[-1].split("?", 1)[0]
        self.calls.append((path, params))
        route = self.routes.get(path)
        if route is None:
            return FakeResponse(404, {"message": "Not Found"})
        return route(params) if callable(route) else route


def repo_json(full_name: str, private: bool = False, owner_type: str = "User", **extra) -> dict:
    owner, name = full_name.split("/")
    data = {
        "id": abs(hash(full_name)) % 10_000_000, "name": name, "full_name": full_name,
        "owner": {"login": owner, "type": owner_type, "html_url": f"https://github.com/{owner}"},
        "private": private, "visibility": "private" if private else "public",
        "description": extra.pop("description", f"{name} project"), "language": extra.pop("language", "Python"),
        "stargazers_count": extra.pop("stars", 10), "forks_count": extra.pop("forks", 2),
        "watchers_count": 10, "open_issues_count": 1, "default_branch": "main",
        "created_at": "2024-01-01T00:00:00Z", "updated_at": "2026-11-01T00:00:00Z",
        "pushed_at": "2026-11-02T00:00:00Z", "html_url": f"https://github.com/{full_name}",
        "clone_url": f"https://github.com/{full_name}.git", "topics": extra.pop("topics", []),
        "license": {"key": "mit", "name": "MIT License", "spdx_id": "MIT"},
    }
    data.update(extra)
    return data


@pytest.fixture
def fake_session():
    return FakeSession()


@pytest.fixture
def client(fake_session):
    return GitHubClient(token="ghp_" + "a" * 36, session=fake_session)


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


@pytest.fixture
def ctx(db, client):
    c = AppContext(db=db, auth=AuthManager(db, env_lookup=lambda: None), settings=AppSettings(), client=client)
    return c
