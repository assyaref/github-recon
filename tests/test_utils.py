from datetime import datetime, timezone

import pytest

from utils import helpers, validators


@pytest.mark.parametrize("name,ok", [
    ("octocat", True), ("a", True), ("my-org-1", True), ("-bad", False), ("bad-", False),
    ("dou--ble", False), ("x" * 39, True), ("x" * 40, False), ("", False), ("has space", False),
])
def test_validate_username(name, ok):
    assert validators.validate_username(name) is ok


@pytest.mark.parametrize("raw,expected", [
    ("octocat/Hello-World", "octocat/Hello-World"),
    ("https://github.com/psf/requests", "psf/requests"),
    ("https://github.com/psf/requests.git", "psf/requests"),
    ("github.com/psf/requests/tree/main/src", "psf/requests"),
    ("git@github.com:psf/requests.git", "psf/requests"),
    ("  owner/repo.name_x  ", "owner/repo.name_x"),
])
def test_parse_repo_ok(raw, expected):
    assert validators.parse_repo(raw) == expected


@pytest.mark.parametrize("raw", ["", "justname", "a/b/c", "-x/repo", "owner/..", "owner/bad name"])
def test_parse_repo_rejects(raw):
    with pytest.raises(ValueError):
        validators.parse_repo(raw)


def test_dates_languages_profiles():
    assert validators.validate_date("2026-01-31")
    assert not validators.validate_date("2026-02-31")
    assert not validators.validate_date("31-01-2026")
    assert validators.validate_language("C++") and validators.validate_language("Jupyter Notebook")
    assert not validators.validate_language("rm -rf /;")
    assert validators.validate_profile_name("work_2") and not validators.validate_profile_name("bad name")


def test_token_format():
    assert validators.validate_token_format("ghp_" + "A" * 36)
    assert validators.validate_token_format("github_pat_" + "a" * 40)
    assert validators.validate_token_format("0123456789abcdef0123456789abcdef01234567")
    assert not validators.validate_token_format("ghp_short")
    assert not validators.validate_token_format("ghp_" + "A" * 30 + " x")
    assert not validators.validate_token_format("")


def test_sanitize_and_parse_int():
    assert validators.sanitize_query("  hello\n\tworld   now ") == "hello world now"
    assert len(validators.sanitize_query("x" * 999)) == 256
    assert validators.parse_int(" 5 ", 1, 10) == 5
    with pytest.raises(ValueError):
        validators.parse_int("11", 1, 10)


def test_helpers_numbers_sizes():
    assert helpers.human_number(999) == "999"
    assert helpers.human_number(1_500) == "1.5K"
    assert helpers.human_number(2_300_000) == "2.3M"
    assert helpers.human_number(None) == "—"
    assert helpers.human_size(512) == "512 B"
    assert helpers.human_size(2048) == "2.0 KB"
    assert helpers.human_size(5 * 1024 * 1024) == "5.0 MB"


def test_helpers_dates():
    assert helpers.fmt_date("2026-12-05T12:44:11Z") == "2026-12-05"
    assert helpers.fmt_date("2026-12-05T12:44:11Z", True) == "2026-12-05 12:44 UTC"
    assert helpers.fmt_date(None) == "—"
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    assert helpers.time_ago("2026-12-04T00:00:00Z", now) == "1d ago"
    assert helpers.time_ago("2025-12-01T00:00:00Z", now) == "1y ago"


def test_helpers_text():
    assert helpers.truncate("abcdef", 4) == "abc…"
    assert helpers.truncate("ab\ncd", 10) == "ab cd"
    assert helpers.slugify("Public Search: FastAPI!") == "public-search-fastapi"
    assert helpers.slugify("***") == "result"
    assert helpers.format_duration(3725) == "01:02:05"
