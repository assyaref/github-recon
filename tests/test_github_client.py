import time

import pytest

from core.github_client import (AuthenticationError, GitHubAPIError, GitHubClient, NotFoundError,
                                PermissionDeniedError, RateLimitError)
from tests.conftest import FakeResponse, FakeSession, repo_json


def test_auth_header_and_repr_hide_token():
    s = FakeSession()
    c = GitHubClient(token="ghp_" + "x" * 36, session=s)
    assert s.headers["Authorization"].startswith("Bearer ")
    assert "ghp_" not in repr(c)
    assert GitHubClient(session=FakeSession()).authenticated is False


def test_get_repo_and_rate_tracking(client, fake_session):
    fake_session.routes["/repos/psf/requests"] = FakeResponse(
        200, repo_json("psf/requests", stars=50000),
        {"X-RateLimit-Limit": "5000", "X-RateLimit-Remaining": "4999", "X-RateLimit-Reset": "1"})
    repo = client.get_repo("psf/requests")
    assert repo.full_name == "psf/requests" and repo.stargazers_count == 50000
    assert client.last_rate["remaining"] == 4999 and client.request_count == 1


@pytest.mark.parametrize("status,body,headers,exc", [
    (401, {"message": "Bad credentials"}, {}, AuthenticationError),
    (404, {"message": "Not Found"}, {}, NotFoundError),
    (403, {"message": "Resource not accessible by personal access token"}, {}, PermissionDeniedError),
    (403, {"message": "API rate limit exceeded"}, {"X-RateLimit-Remaining": "0",
                                                    "X-RateLimit-Reset": str(int(time.time()) + 90)}, RateLimitError),
    (422, {"message": "Validation Failed", "errors": [{"message": "bad q"}]}, {}, GitHubAPIError),
    (500, {"message": "boom"}, {}, GitHubAPIError),
])
def test_error_mapping(client, fake_session, status, body, headers, exc):
    fake_session.routes["/repos/a/b"] = FakeResponse(status, body, headers)
    with pytest.raises(exc) as info:
        client.get_repo("a/b")
    if status == 422:
        assert "bad q" in str(info.value)


def test_rate_limit_message_mentions_token_for_guest():
    s = FakeSession({"/repos/a/b": FakeResponse(403, {"message": "API rate limit exceeded"},
                                                {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"})})
    with pytest.raises(RateLimitError) as info:
        GitHubClient(session=s).get_repo("a/b")
    assert "token" in str(info.value).lower()


def test_secondary_rate_limit_retries_once(client, fake_session, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    responses = [FakeResponse(403, {"message": "secondary"}, {"Retry-After": "1"}),
                 FakeResponse(200, repo_json("a/b"))]
    fake_session.routes["/repos/a/b"] = lambda params: responses.pop(0)
    assert client.get_repo("a/b").full_name == "a/b"


def test_network_error_is_wrapped(client, fake_session):
    import requests

    def boom(params):
        raise requests.ConnectionError("down")
    fake_session.routes["/rate_limit"] = boom
    with pytest.raises(GitHubAPIError, match="Cannot reach"):
        client.rate_limit()


def test_paginate_follows_next_links(client, fake_session):
    page2_url = "https://api.github.com/user/repos?page=2"
    fake_session.routes["/user/repos"] = lambda params: (
        FakeResponse(200, [repo_json("me/a"), repo_json("me/b")], links={"next": {"url": page2_url}})
        if params else FakeResponse(200, [repo_json("me/c")]))
    repos = client.list_accessible_repos()
    assert [r.full_name for r in repos] == ["me/a", "me/b", "me/c"]
    assert client.paginate("/user/repos", limit=1)[0]["full_name"] == "me/a"


def test_search_paging_and_limit(client, fake_session):
    def handler(params):
        page, per = params["page"], params["per_page"]
        items = [repo_json(f"o/r{(page - 1) * per + i}") for i in range(per)]
        return FakeResponse(200, {"total_count": 5000, "incomplete_results": False, "items": items})
    fake_session.routes["/search/repositories"] = handler
    repos, total, incomplete = client.search_repositories("x", sort="stars", limit=150)
    assert len(repos) == 150 and total == 5000 and not incomplete
    pages = [p["page"] for path, p in fake_session.calls]
    assert pages == [1, 2] and fake_session.calls[0][1]["sort"] == "stars"


def test_contributors_204_empty(client, fake_session):
    fake_session.routes["/repos/a/b/contributors"] = FakeResponse(204, None)
    assert client.list_contributors("a/b") == []


def test_list_dir_rejects_file(client, fake_session):
    fake_session.routes["/repos/a/b/contents/README.md"] = FakeResponse(200, {"type": "file", "name": "README.md"})
    with pytest.raises(GitHubAPIError):
        client.list_dir("a/b", "README.md")


def test_only_get_requests_are_made(client, fake_session):
    fake_session.routes["/rate_limit"] = FakeResponse(200, {"resources": {}})
    client.rate_limit()  # FakeSession asserts method == GET


def _numbered_search(fake_session, total=2972):
    def route(params):
        page, per = params["page"], params["per_page"]
        first = (page - 1) * per
        items = [repo_json(f"o/r{i}") for i in range(first, min(first + per, total, 1000))]
        return FakeResponse(200, {"total_count": total, "items": items})
    fake_session.routes["/search/repositories"] = route


def test_search_offset_returns_the_next_slice(client, fake_session):
    _numbered_search(fake_session)
    repos, total, _ = client.search_repositories("bni", limit=30, offset=30)
    assert [r.name for r in repos] == [f"r{i}" for i in range(30, 60)] and total == 2972
    assert fake_session.calls[-1][1]["per_page"] == 100 and fake_session.calls[-1][1]["page"] == 1


def test_search_offset_stops_at_api_ceiling(client, fake_session):
    _numbered_search(fake_session)
    repos, _, _ = client.search_repositories("bni", limit=100, offset=980)
    assert [r.name for r in repos][-1] == "r999" and len(repos) == 20
    calls = len(fake_session.calls)
    assert client.search_repositories("bni", limit=30, offset=1000)[0] == []
    assert len(fake_session.calls) == calls  # past 1,000 nothing is requested
