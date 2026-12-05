import base64

import pytest

from core.models import Branch, ContentItem, Contributor, Repository, UserProfile
from modules import (api_monitor, branches, code_explorer, contributors, organization,
                     private_search, public_search, user_intelligence)
from modules.public_search import SearchCriteria, build_query, has_search_term
from tests.conftest import FakeResponse, repo_json


def R(full, private=False, owner_type="User", **kw) -> Repository:
    return Repository.model_validate(repo_json(full, private, owner_type, **kw))


# --------------------------------------------------------- 01 public search
def test_build_query_full():
    q = build_query(SearchCriteria(keyword="  web   api ", in_fields="name,description", language="Jupyter Notebook",
                                   min_stars=100, min_forks=5, updated_after="2026-01-01"))
    assert q == 'web api in:name,description language:"Jupyter Notebook" stars:>=100 forks:>=5 pushed:>=2026-01-01 is:public'


def test_build_query_minimal_and_visibility():
    assert build_query(SearchCriteria(keyword="x", visibility=None)) == "x"
    assert build_query(SearchCriteria(language="go")) == "language:go is:public"
    assert not has_search_term(SearchCriteria())
    assert has_search_term(SearchCriteria(min_stars=0))


def test_public_search_uses_client(ctx, fake_session):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(
        200, {"total_count": 1, "items": [repo_json("psf/requests")]})
    repos, total, incomplete, q = public_search.search(ctx, SearchCriteria(keyword="requests", sort="stars"), 10)
    assert total == 1 and repos[0].full_name == "psf/requests" and q.endswith("is:public")
    assert fake_session.calls[0][1]["sort"] == "stars"


# --------------------------------------------------- 02/03 private + all
def test_classify_and_filter():
    repos = [R("agent/secret", True, description="internal billing"),
             R("acme/core", True, "Organization", description="platform core"),
             R("friend/tool", True, description="cli helper"),
             R("agent/public-site", False)]
    assert private_search.classify(repos[0], "Agent") == "owned"
    assert private_search.classify(repos[1], "agent") == "organization"
    assert private_search.classify(repos[2], "agent") == "collaborator"
    assert len(private_search.filter_repos(repos, "agent")) == 3
    assert [r.full_name for r in private_search.filter_repos(repos, "agent", ownership="organization")] == ["acme/core"]
    assert [r.full_name for r in private_search.filter_repos(repos, "agent", "billing", "description")] == ["agent/secret"]
    assert private_search.filter_repos(repos, "agent", "billing", "name") == []
    assert len(private_search.filter_repos(repos, "agent", visibility="all")) == 4
    assert [r.full_name for r in private_search.filter_repos(repos, "agent", visibility="public")] == ["agent/public-site"]


def test_matches_multiword_and_topics():
    r = R("a/b", topics=["security", "cli"], description="Recon tool")
    assert private_search.matches(r, "recon cli")
    assert not private_search.matches(r, "recon web")


def test_merge_unique():
    a, b, c = R("x/a"), R("x/b"), R("X/A")
    assert [r.full_name for r in private_search.merge_unique([a, b], [c])] == ["x/a", "x/b"]


def test_search_all_merges_private_inventory(ctx, fake_session):
    ctx.user = UserProfile(login="agent")
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(
        200, {"total_count": 2, "items": [repo_json("world/recon-x"), repo_json("agent/recon-private", True)]})
    fake_session.routes["/user/repos"] = FakeResponse(200, [repo_json("agent/recon-private", True),
                                                            repo_json("acme/recon-internal", True, "Organization"),
                                                            repo_json("agent/other", True)])
    repos, total = private_search.search_all(ctx, "recon", 10)
    names = [r.full_name for r in repos]
    assert names == ["agent/recon-private", "acme/recon-internal", "world/recon-x"]
    assert total == 3
    assert "is:" not in fake_session.calls[0][1]["q"]




# ------------------------------------------------- 01 global search (v2)
from modules import global_search  # noqa: E402


def test_global_query_all_qualifiers():
    c = global_search.SearchCriteria(keyword="zimbra mail server", language="PHP", topics=["email", "Self Hosted"],
                                     user="octo", org="acme", min_stars=100, min_forks=50,
                                     created_after="2025-01-01", pushed_after="2026-01-01", license="MIT",
                                     visibility=None, archived=False)
    assert global_search.build_query(c) == (
        'zimbra mail server language:PHP topic:email topic:"self hosted" user:octo org:acme stars:>=100 '
        'forks:>=50 created:>=2025-01-01 pushed:>=2026-01-01 license:mit archived:false')


def test_global_query_keeps_raw_qualifiers_and_no_duplicate_visibility():
    c = global_search.SearchCriteria(keyword="react admin stars:>100 is:public", visibility="public")
    assert global_search.build_query(c) == "react admin stars:>100 is:public"
    assert global_search.build_query(global_search.SearchCriteria(keyword="x", visibility="private")) == "x is:private"


def test_created_sort_is_local_and_not_sent_to_api(ctx, fake_session):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 2, "items": [
        repo_json("a/old", created_at="2020-01-01T00:00:00Z"), repo_json("a/new", created_at="2026-01-01T00:00:00Z")]})
    repos, total, _, q = global_search.search(ctx, global_search.SearchCriteria(keyword="x", sort="created"), 10)
    assert [r.full_name for r in repos] == ["a/new", "a/old"]
    assert "sort" not in fake_session.calls[0][1]


def test_api_sorts_are_forwarded(ctx, fake_session):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 0, "items": []})
    global_search.search(ctx, global_search.SearchCriteria(keyword="x", sort="updated", order="asc"), 5)
    assert fake_session.calls[0][1]["sort"] == "updated" and fake_session.calls[0][1]["order"] == "asc"


def test_repo_url_detection():
    assert global_search.looks_like_repo_url("https://github.com/psf/requests")
    assert global_search.looks_like_repo_url("git@github.com:psf/requests.git")
    assert not global_search.looks_like_repo_url("python network scanner")


def test_has_search_term_v2():
    assert global_search.has_search_term(global_search.SearchCriteria(topics=["ai"]))
    assert global_search.has_search_term(global_search.SearchCriteria(license="mit"))
    assert not global_search.has_search_term(global_search.SearchCriteria(visibility=None))


def test_search_results_feed_statistics(ctx, fake_session):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 2, "items": [
        repo_json("a/x", stars=10, forks=1, language="Go"), repo_json("org/y", False, "Organization", stars=5)]})
    repos, *_ = global_search.search(ctx, global_search.SearchCriteria(keyword="x"), 10)
    ctx.set_result("t", "repositories", [r.to_record() for r in repos], module="global_search", query="x")
    s = ctx.db.stats()
    assert (s["total"], s["public"], s["stars"], s["forks"], s["orgs"], s["searches"]) == (2, 2, 15, 3, 1, 1)
    assert ctx.db.language_distribution()[0] == ("Go", 1)


# ------------------------------------------------ keyword-only search
def test_quick_search_runs_without_prompts(ctx, fake_session, monkeypatch):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 1, "items": [repo_json("a/fastapi")]})
    shown = {}
    monkeypatch.setattr(global_search, "browse_results", lambda c, repos, title, show_perm=False, **k: shown.update(n=len(repos)))
    global_search.quick_search(ctx, "fastapi", None, "global_search", "T")
    assert shown["n"] == 1 and fake_session.calls[0][1]["q"] == "fastapi"
    assert ctx.db.list_history()[0]["query"] == "fastapi"


def test_keyword_loop_enter_searches_and_blank_exits(ctx, fake_session, monkeypatch):
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 0, "items": []})
    answers = iter(["react admin", "nextjs", ""])
    monkeypatch.setattr(global_search, "ask", lambda *a, **k: next(answers))
    monkeypatch.setattr(global_search, "browse_results", lambda *a, **k: None)
    global_search.keyword_loop(ctx, "public", "public_search", "T", allow_visibility=False)
    assert [c[1]["q"] for c in fake_session.calls] == ["react admin is:public", "nextjs is:public"]


def test_cli_direct_search_json(ctx, fake_session, capsys):
    import json
    import main
    fake_session.routes["/search/repositories"] = lambda p: FakeResponse(200, {"total_count": 9, "items": [repo_json("x/zimbra")]})
    args = main.build_parser().parse_args(["zimbra", "mail", "--json", "-n", "5", "--public"])
    assert main.direct_search(ctx, args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["query"] == "zimbra mail is:public" and out["results"][0]["full_name"] == "x/zimbra"
    assert fake_session.calls[0][1]["per_page"] == 5


def test_cli_private_requires_token(ctx):
    import main
    assert main.direct_search(ctx, main.build_parser().parse_args(["x", "--private"])) == 2


def test_keyword_loop_back_from_results_keeps_loop(ctx, fake_session, monkeypatch):
    from ui.components import GoBack
    answers = iter(["react", "vue", "b"])

    def ask(*a, **k):
        v = next(answers)
        if v == "b":
            raise GoBack
        return v
    calls = []

    def quick(_ctx, kw, *a, **k):
        calls.append(kw)
        raise GoBack  # operator typed 'b' inside the results list
    monkeypatch.setattr(global_search, "ask", ask)
    monkeypatch.setattr(global_search, "quick_search", quick)
    with pytest.raises(GoBack):  # 'b' at the keyword prompt -> main menu
        global_search.keyword_loop(ctx, None, "global_search", "T", allow_visibility=True)
    assert calls == ["react", "vue"]
