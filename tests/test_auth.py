import logging

import pytest

from core import security
from core.authentication import AuthManager
from core.github_client import AuthenticationError, GitHubClient
from tests.conftest import FakeResponse, FakeSession

TOKEN = "ghp_" + "Z" * 36


def test_mask_token_never_reveals_full_token():
    masked = security.mask_token(TOKEN)
    assert masked.startswith("ghp_") and masked.endswith("ZZZZ")
    assert TOKEN not in masked and "*" in masked
    assert security.mask_token("short") == "*****"
    assert security.mask_token(None) == "—"


def test_redact_removes_credentials():
    text = f"token={TOKEN} and github_pat_{'b' * 30} Authorization: Bearer abc.def.ghi"
    out = security.redact(text)
    assert TOKEN not in out and "github_pat_" not in out and "abc.def.ghi" not in out
    assert out.count("[REDACTED]") == 3


def test_token_kind():
    assert security.token_kind("github_pat_x") == "Fine-grained PAT"
    assert security.token_kind(TOKEN) == "Classic PAT"
    assert security.token_kind("weird") == "Unknown format"


def test_encrypt_roundtrip_and_not_plaintext():
    stored = security.encrypt_token(TOKEN)
    assert TOKEN not in stored
    assert security.decrypt_token(stored) == TOKEN


def test_decrypt_unknown_scheme():
    with pytest.raises(ValueError):
        security.decrypt_token("rot13:abc")


def test_logger_redacts(tmp_path, caplog):
    from utils.logger import RedactFilter
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "using %s", (TOKEN,), None)
    RedactFilter().filter(rec)
    assert TOKEN not in rec.getMessage()


def _factory(user_ok: bool):
    def make(token=None):
        routes = {"/user": FakeResponse(200, {"login": "agent", "public_repos": 3},
                                        {"X-OAuth-Scopes": "repo, read:org"})
                  if user_ok else FakeResponse(401, {"message": "Bad credentials"})}
        return GitHubClient(token=token, session=FakeSession(routes))
    return make


def test_add_profile_stores_encrypted_and_activates(db):
    auth = AuthManager(db, client_factory=_factory(True), env_lookup=lambda: None)
    user = auth.add_profile("work", TOKEN)
    assert user.login == "agent"
    raw = db.get_profile("work")
    assert raw["active"] == 1 and TOKEN not in raw["token"]
    assert all("token" not in p for p in auth.profiles())
    resolved = auth.resolve()
    assert resolved.source == "PROFILE" and resolved.token == TOKEN and resolved.profile == "work"


def test_add_profile_rejects_bad_token(db):
    auth = AuthManager(db, client_factory=_factory(False), env_lookup=lambda: None)
    with pytest.raises(AuthenticationError):
        auth.add_profile("work", TOKEN)
    assert db.list_profiles() == []


def test_add_profile_rejects_bad_name(db):
    auth = AuthManager(db, client_factory=_factory(True), env_lookup=lambda: None)
    with pytest.raises(ValueError):
        auth.add_profile("bad name!", TOKEN)


def test_env_token_has_priority_and_signout(db):
    auth = AuthManager(db, client_factory=_factory(True), env_lookup=lambda: "ghp_" + "E" * 36)
    auth.add_profile("p1", TOKEN)
    assert auth.resolve().source == "ENV"
    auth2 = AuthManager(db, client_factory=_factory(True), env_lookup=lambda: None)
    auth2.sign_out()
    assert auth2.resolve().source == "GUEST"


def test_switch_and_remove(db):
    auth = AuthManager(db, client_factory=_factory(True), env_lookup=lambda: None)
    auth.add_profile("a", TOKEN)
    auth.add_profile("b", TOKEN, activate=False)
    auth.switch("b")
    assert auth.resolve().profile == "b"
    with pytest.raises(KeyError):
        auth.switch("missing")
    assert auth.remove("b") is True
    assert auth.resolve().source == "GUEST"


def test_corrupted_token_degrades_to_guest(db):
    db.upsert_profile("broken", "x", "b64:!!!not-base64")
    db.set_active("broken")
    r = AuthManager(db, env_lookup=lambda: None).resolve()
    assert r.token is None and r.error


def test_database_settings_and_history(db):
    assert db.get_setting("missing", 7) == 7
    db.set_setting("app", {"max_results": 5})
    assert db.get_setting("app") == {"max_results": 5}
    db.add_history("public_search", "fastapi", 3)
    db.add_history("branches", "a/b", 2)
    hist = db.list_history()
    assert [h["module"] for h in hist] == ["branches", "public_search"]
    assert db.clear_history() == 2 and db.list_history() == []


# ------------------------------------------------------------ v2 additions
def test_permission_probes(ctx, fake_session):
    from modules import auth_center
    fake_session.routes["/user"] = FakeResponse(200, {"login": "agent"})
    fake_session.routes["/user/repos"] = FakeResponse(200, [])
    fake_session.routes["/user/orgs"] = FakeResponse(403, {"message": "Resource not accessible by personal access token"})
    fake_session.routes["/search/repositories"] = FakeResponse(200, {"total_count": 0, "items": []})
    res = {r["capability"]: r for r in auth_center.check_permissions(ctx)}
    assert res["Authenticated user"]["allowed"] and res["Private repositories"]["allowed"]
    assert not res["Organization membership"]["allowed"] and res["Organization membership"]["status"] == 403


def test_api_monitor_telemetry(client, fake_session):
    fake_session.routes["/rate_limit"] = FakeResponse(200, {"resources": {}})
    fake_session.routes["/repos/a/b"] = FakeResponse(404, {"message": "Not Found"})
    client.rate_limit()
    with pytest.raises(Exception):
        client.get_repo("a/b")
    mon = client.monitor
    assert mon.total_requests == 2 and mon.status_counts[200] == 1 and mon.status_counts[404] == 1
    assert mon.error_rate() == 50.0 and mon.recent_errors()[0]["path"] == "/repos/a/b"
    assert mon.latency_stats()["count"] == 2


def test_api_monitor_pagination_status(client, fake_session):
    fake_session.routes["/user/repos"] = FakeResponse(200, [], links={})
    client.list_accessible_repos()
    assert client.monitor.pages_fetched == 1 and client.monitor.last_pagination["has_next"] is False


def test_database_search_history_filters(db):
    db.add_history("global_search", "react admin", 30)
    db.add_history("public_search", "python scanner", 10)
    db.add_history("global_search", "nextjs ecommerce", 5)
    assert [h["query"] for h in db.search_history("global_search")] == ["nextjs ecommerce", "react admin"]
    assert [h["query"] for h in db.search_history(text="scanner")] == ["python scanner"]
    assert db.history_modules() == ["global_search", "public_search"]
    assert db.stats()["results"] == 45


def test_record_repos_upserts(db):
    db.record_repos([{"full_name": "a/b", "visibility": "public", "stars": 1, "language": "Go"}])
    db.record_repos([{"full_name": "A/B", "visibility": "public", "stars": 9, "language": "Go"},
                     {"full_name": "c/d", "visibility": "private", "stars": 0}])
    s = db.stats()
    assert (s["total"], s["public"], s["private"], s["stars"], s["languages"]) == (2, 1, 1, 9, 1)
    assert db.clear_discovered() == 2
