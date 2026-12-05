import base64

import pytest

from core.models import Branch, ContentItem, Contributor, Repository, UserProfile
from modules import (api_monitor, branches, code_explorer, contributors, organization,
                     user_intelligence)
from tests.conftest import FakeResponse, repo_json


def R(full, private=False, owner_type="User", **kw) -> Repository:
    return Repository.model_validate(repo_json(full, private, owner_type, **kw))


def test_repository_record_and_permission():
    r = R("a/b", True, permissions={"admin": False, "push": True, "pull": True})
    rec = r.to_record()
    assert rec["visibility"] == "private" and rec["permission"] == "push" and rec["license"] == "MIT"
    assert R("a/c").permission_level == "—"


# ----------------------------------------------------- 04/05 user & org
def test_language_breakdown():
    repos = [R("a/1", language="Go"), R("a/2", language="Python"), R("a/3", language="Go"), R("a/4", language=None)]
    assert user_intelligence.language_breakdown(repos) == [("Go", 2), ("Python", 1)]


def test_user_gather_uses_public_orgs_for_others(ctx, fake_session):
    fake_session.routes["/users/octo"] = FakeResponse(200, {"login": "octo", "followers": 5})
    fake_session.routes["/users/octo/orgs"] = FakeResponse(200, [{"login": "github"}])
    fake_session.routes["/users/octo/repos"] = FakeResponse(200, [repo_json("octo/a", stars=1),
                                                                  repo_json("octo/b", stars=9)])
    user, orgs, repos = user_intelligence.gather(ctx, "octo")
    assert user.followers == 5 and orgs[0]["login"] == "github"
    assert [r.full_name for r in repos] == ["octo/b", "octo/a"]
    assert all(path != "/user/orgs" for path, _ in fake_session.calls)


def test_org_summary():
    s = organization.summarize([R("o/a", True, stars=5), R("o/b", stars=50, archived=True)])
    assert s == {"total": 2, "private": 1, "archived": 1, "stars": 55, "top": "o/b"}
    assert organization.summarize([])["top"] is None


# --------------------------------------------------------- 07 code explorer
def _file(content: bytes, size=None, **kw):
    return {"type": "file", "size": len(content) if size is None else size, "encoding": "base64",
            "content": base64.b64encode(content).decode(), **kw}


def test_decode_content_cases():
    assert code_explorer.decode_content(_file(b"print('hi')\n"), 1024) == ("print('hi')\n", None)
    text, reason = code_explorer.decode_content(_file(b"x" * 10, size=5000), 1024)
    assert text is None and "limit" in reason
    text, reason = code_explorer.decode_content(_file(b"\x89PNG\x00\x00"), 1024)
    assert text is None and "Binary" in reason
    assert code_explorer.decode_content({"type": "dir"}, 10)[0] is None
    assert code_explorer.decode_content({"type": "file", "size": 0, "encoding": "none", "content": ""}, 10) == ("", None)
    text, reason = code_explorer.decode_content({"type": "file", "size": 5, "encoding": "none", "content": ""}, 10)
    assert text is None and "not provided" in reason


def test_sort_items_and_config_detection():
    items = [ContentItem(name=n, path=n, type=t) for n, t in
             [("zeta.py", "file"), ("src", "dir"), ("Dockerfile", "file"), ("docs", "dir"), ("package.json", "file")]]
    assert [i.name for i in code_explorer.sort_items(items)] == ["docs", "src", "Dockerfile", "package.json", "zeta.py"]
    assert {i.name for i in code_explorer.find_config_files(items)} == {"Dockerfile", "package.json"}


def test_parent_path():
    assert code_explorer.parent_path("a/b/c") == "a/b"
    assert code_explorer.parent_path("a") == ""


def test_tree_structure_nesting_and_limit():
    entries = [{"path": "src", "type": "tree"}, {"path": "src/app.py", "type": "blob", "size": 10},
               {"path": "README.md", "type": "blob", "size": 3}, {"path": "src/lib", "type": "tree"},
               {"path": "src/lib/x.py", "type": "blob", "size": 1}]
    nested, used = code_explorer.tree_structure(entries)
    assert used == 5
    assert nested == {"README.md": 3, "src/": {"app.py": 10, "lib/": {"x.py": 1}}}
    _, used = code_explorer.tree_structure(entries, limit=2)
    assert used == 2
    code_explorer.render_tree(nested, "repo@main")  # renders without error


# -------------------------------------------------------- 08 / 09 / 11
def test_branch_analysis_and_order():
    bs = [Branch(name="feature", commit={"sha": "1" * 40}), Branch(name="release", protected=True, commit={"sha": "2" * 40}),
          Branch(name="main", protected=True, commit={"sha": "3" * 40})]
    s = branches.analyze(bs, "main")
    assert s["total"] == 3 and s["protected"] == 2 and s["default_present"]
    assert [b.name for b in branches.order(bs, "main")] == ["main", "release", "feature"]
    recs = branches.to_records(bs, "main", "a/b")
    assert recs[2] == {"repository": "a/b", "branch": "main", "default": True, "protected": True, "commit_sha": "3" * 40}


def test_contributor_ranking_with_ties_and_anon():
    cs = [Contributor(login="b", contributions=10), Contributor(login="a", contributions=10),
          Contributor(login="c", contributions=5), Contributor(name="Ghost", contributions=0, type="Anonymous")]
    ranked = contributors.rank(cs)
    assert [(r["rank"], r["username"]) for r in ranked] == [(1, "a"), (1, "b"), (3, "c"), (4, "Ghost (anon)")]
    assert ranked[0]["share_pct"] == 40.0
    assert contributors.rank([]) == []


def test_rate_rows():
    rows = api_monitor.rows_from({"resources": {"core": {"limit": 5000, "remaining": 4000, "reset": 1100, "used": 1000},
                                                "search": {"limit": 30, "remaining": 30, "reset": 1000}}}, now=1000)
    assert rows[0] == {"resource": "core", "limit": 5000, "used": 1000, "remaining": 4000, "reset_in": 100,
                       "reset_at": rows[0]["reset_at"]}
    assert rows[1]["used"] == 0 and rows[1]["reset_in"] == 0


# ------------------------------------------------------- v2 additions
from datetime import datetime, timezone  # noqa: E402

from modules import analytics  # noqa: E402

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


def _commit(date, login):
    return {"commit": {"committer": {"date": date}, "author": {"name": login}}, "author": {"login": login}}


def test_analytics_report():
    repo = R("o/r", stars=1000, forks=100, created_at="2024-12-05T00:00:00Z", pushed_at="2026-11-25T00:00:00Z")
    commits = [_commit("2026-12-01T00:00:00Z", "a"), _commit("2026-10-01T00:00:00Z", "b"),
               _commit("2025-01-01T00:00:00Z", "a")]
    rep = analytics.build_report(repo, {"Python": 300, "Shell": 100},
                                 [Branch(name="main", protected=True), Branch(name="dev")],
                                 [Contributor(login="a", contributions=30), Contributor(login="b", contributions=10)],
                                 commits, now=NOW)
    assert rep["age_days"] == 730 and rep["days_since_last_push"] == 10 and rep["activity_status"] == "active"
    assert rep["fork_to_star_ratio"] == 0.1 and rep["stars_per_year"] == 500.0
    assert rep["languages"][0] == {"language": "Python", "bytes": 300, "share_pct": 75.0}
    assert rep["branches_total"] == 2 and rep["branches_protected"] == 1
    assert rep["top_contributor"] == "a" and rep["top_contributor_share_pct"] == 75.0
    ca = rep["commit_activity"]
    assert (ca["last_30d"], ca["last_90d"], ca["last_365d"], ca["distinct_authors"]) == (1, 2, 2, 2)
    flat = analytics.flat_record(rep)
    assert flat["languages"] == "Python 75.0%, Shell 25.0%" and flat["commits_sampled"] == 3


def test_analytics_unavailable_parts_and_status():
    rep = analytics.build_report(R("o/r", stars=0), {}, None, None, None, now=NOW)
    assert rep["fork_to_star_ratio"] is None and "branches_total" not in rep and "commit_activity" not in rep
    assert [analytics.activity_status(d) for d in (None, 5, 100, 300, 900)] == \
        ["unknown", "active", "maintained", "slowing", "dormant"]


def test_analytics_gather_tolerates_empty_repo(ctx, fake_session):
    fake_session.routes["/repos/o/r"] = FakeResponse(200, repo_json("o/r"))
    fake_session.routes["/repos/o/r/languages"] = FakeResponse(200, {})
    fake_session.routes["/repos/o/r/branches"] = FakeResponse(200, [])
    fake_session.routes["/repos/o/r/contributors"] = FakeResponse(204, None)
    fake_session.routes["/repos/o/r/commits"] = FakeResponse(409, {"message": "Git Repository is empty."})
    rep = analytics.gather(ctx, "o/r")
    assert rep["branches_total"] == 0 and rep["contributors_listed"] == 0
    assert "commit_activity" not in rep and "empty" in rep["_notes"][0]


def test_branch_comparison_rows():
    rows = dict(branches.comparison_rows({"status": "ahead", "ahead_by": 3, "behind_by": 0, "total_commits": 3,
                                          "files": [{"additions": 5, "deletions": 1}, {"additions": 2, "deletions": 0}],
                                          "merge_base_commit": {"sha": "abcdef1234567890"}}))
    assert rows["STATUS"] == "AHEAD" and rows["FILES CHANGED"] == "2" and rows["ADDITIONS / DELETIONS"] == "+7 / -1"
    assert rows["MERGE BASE"] == "abcdef123456"


def test_org_languages_and_activity():
    repos = [R("o/a", language="Go", pushed_at="2026-12-01T00:00:00Z"),
             R("o/b", language="Go", pushed_at="2026-08-01T00:00:00Z"),
             R("o/c", language="Rust", pushed_at="2020-01-01T00:00:00Z")]
    assert organization.languages(repos) == [("Go", 2), ("Rust", 1)]
    assert organization.activity(repos, NOW) == {"30d": 1, "90d": 1, "365d": 2, "older": 1}


def test_framework_detection_and_metadata():
    fw = code_explorer.detect_frameworks(["package.json", "next.config.js", "Dockerfile", "App.csproj", "README.md"])
    assert fw == ["Node.js", "Next.js", "Docker", ".NET"]
    meta = dict(code_explorer.file_metadata({"path": "src/main.py", "size": 2048, "sha": "1234567890abcdef",
                                             "html_url": "https://x"}, "a\nb\n"))
    assert meta["EXTENSION"] == ".py" and meta["LINES"] == 2 and meta["SIZE"] == "2.0 KB" and meta["SHA"] == "1234567890ab"


def test_client_new_endpoints(client, fake_session):
    fake_session.routes["/repos/o/r/languages"] = FakeResponse(200, {"Go": 10})
    fake_session.routes["/repos/o/r/compare/main...dev"] = FakeResponse(200, {"status": "ahead"})
    fake_session.routes["/orgs/acme/public_members"] = FakeResponse(200, [{"login": "m1"}])
    assert client.get_languages("o/r") == {"Go": 10}
    assert client.compare("o/r", "main", "dev")["status"] == "ahead"
    assert client.list_org_public_members("acme")[0]["login"] == "m1"
    assert client.probe("/nope") == (False, 404, "Not found — or not accessible with the current credentials.")


def test_browse_results_n_on_last_page_loads_more(ctx, monkeypatch):
    from modules import repository
    from ui.components import GoBack
    first = [Repository.model_validate(repo_json(f"o/r{i}")) for i in range(30)]
    asked = []

    def load_more(offset):
        asked.append(offset)
        return [Repository.model_validate(repo_json(f"o/r{i}")) for i in range(offset, offset + 30)]
    answers = iter(["n", "n", "p", "n", "b"])  # page 2, load 30-59 -> page 3, back to 2, 3 again (cached)

    def ask(*a, **k):
        v = next(answers)
        if v == "b":
            raise GoBack
        return v
    monkeypatch.setattr(repository, "ask", ask)
    shown = []
    monkeypatch.setattr(repository, "repo_table", lambda chunk, title, *a, **k: shown.append(title) or "")
    ctx.set_result("t", "repositories", [r.to_record() for r in first])
    repository.browse_results(ctx, first, "T", total=2972, load_more=load_more)
    assert asked == [30]
    assert len(ctx.last_result.records) == 60
    assert "page 3/3" in shown[-1] and "60 loaded of 2,972" in shown[-1]


def test_browse_results_without_loader_says_last_page(ctx, monkeypatch):
    from modules import repository
    from ui.components import GoBack
    repos = [Repository.model_validate(repo_json(f"o/r{i}")) for i in range(5)]
    answers = iter(["n", "b"])

    def ask(*a, **k):
        v = next(answers)
        if v == "b":
            raise GoBack
        return v
    msgs = []
    monkeypatch.setattr(repository, "ask", ask)
    monkeypatch.setattr(repository, "info", msgs.append)
    monkeypatch.setattr(repository, "error", lambda m: pytest.fail(m))
    repository.browse_results(ctx, repos, "T")
    assert msgs == ["Last page."]
