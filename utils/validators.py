"""Input validation for everything the user types."""
from __future__ import annotations

import re
from datetime import datetime

USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
LANGUAGE_RE = re.compile(r"^[A-Za-z0-9+#.\- ]{1,40}$")
PROFILE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
URL_RE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.I)
SSH_RE = re.compile(r"^git@github\.com:([^/\s]+)/([^/\s]+)$", re.I)


def validate_username(value: str) -> bool:
    return bool(value) and bool(USERNAME_RE.match(value.strip()))


def parse_repo(value: str) -> str:
    """Accept 'owner/repo', an https GitHub URL or an SSH remote; return 'owner/repo'."""
    text = (value or "").strip()
    m = URL_RE.match(text) or SSH_RE.match(text)
    if m:
        owner, name = m.group(1), m.group(2)
    elif text.count("/") == 1:
        owner, name = text.split("/")
    else:
        raise ValueError("Use the format owner/repository or a github.com URL.")
    if name.endswith(".git"):
        name = name[:-4]
    if not USERNAME_RE.match(owner):
        raise ValueError(f"Invalid owner name: {owner!r}")
    if not REPO_NAME_RE.match(name) or name in (".", ".."):
        raise ValueError(f"Invalid repository name: {name!r}")
    return f"{owner}/{name}"


def validate_date(value: str) -> bool:
    try:
        datetime.strptime(value.strip(), "%Y-%m-%d")
        return True
    except (ValueError, AttributeError):
        return False


def validate_language(value: str) -> bool:
    return bool(LANGUAGE_RE.match((value or "").strip()))


def validate_profile_name(value: str) -> bool:
    return bool(PROFILE_RE.match((value or "").strip()))


def validate_token_format(token: str) -> bool:
    """Cheap sanity check before sending a token to GitHub (GitHub remains the authority)."""
    t = (token or "").strip()
    if not t or any(c.isspace() for c in t):
        return False
    if t.startswith(("ghp_", "gho_", "ghu_", "ghs_", "ghr_")):
        return len(t) >= 36
    if t.startswith("github_pat_"):
        return len(t) >= 40
    return bool(re.fullmatch(r"[0-9a-f]{40}", t))  # legacy 40-hex tokens


def sanitize_query(value: str, max_len: int = 256) -> str:
    """Collapse whitespace and strip characters that would break the search syntax."""
    text = re.sub(r"[\r\n\t]+", " ", value or "")
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text[:max_len]


def parse_int(value: str, minimum: int | None = None, maximum: int | None = None) -> int:
    n = int(str(value).strip())
    if minimum is not None and n < minimum:
        raise ValueError(f"Value must be ≥ {minimum}")
    if maximum is not None and n > maximum:
        raise ValueError(f"Value must be ≤ {maximum}")
    return n
