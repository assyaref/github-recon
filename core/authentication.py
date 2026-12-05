"""Account profiles and token resolution.

Token priority: GITHUB_TOKEN / GH_TOKEN environment (or .env) > active saved profile.
Saved tokens are encrypted at rest (see core.security) and never printed in full.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from config.settings import env_token
from core.database import Database
from core.github_client import GitHubClient
from core.models import UserProfile
from core.security import decrypt_token, encrypt_token
from utils.logger import get_logger
from utils.validators import validate_profile_name

log = get_logger("auth")


@dataclass
class ResolvedToken:
    token: str | None
    source: str            # "ENV", "PROFILE" or "GUEST"
    profile: str | None = None
    error: str | None = None


class AuthManager:
    def __init__(self, db: Database, client_factory: Callable[..., GitHubClient] = GitHubClient,
                 env_lookup: Callable[[], str | None] = env_token):
        self.db = db
        self.client_factory = client_factory
        self.env_lookup = env_lookup

    def resolve(self) -> ResolvedToken:
        tok = self.env_lookup()
        if tok:
            return ResolvedToken(tok, "ENV")
        prof = self.db.get_active_profile()
        if prof:
            try:
                return ResolvedToken(decrypt_token(prof["token"]), "PROFILE", prof["name"])
            except Exception as exc:  # corrupted / other-user DPAPI blob
                log.warning("Could not decrypt profile %s: %s", prof["name"], type(exc).__name__)
                return ResolvedToken(None, "GUEST", prof["name"],
                                     f"Stored token for profile '{prof['name']}' could not be decrypted.")
        return ResolvedToken(None, "GUEST")

    def validate(self, token: str) -> tuple[UserProfile, str | None]:
        """Check a token against GET /user. Returns the user and its OAuth scopes (classic PATs)."""
        client = self.client_factory(token=token)
        user = client.get_authenticated_user()
        return user, client.last_scopes

    def add_profile(self, name: str, token: str, activate: bool = True) -> UserProfile:
        if not validate_profile_name(name):
            raise ValueError("Profile name must be 1-32 chars: letters, digits, '-' or '_'.")
        token = token.strip()
        user, _ = self.validate(token)
        self.db.upsert_profile(name, user.login, encrypt_token(token))
        if activate:
            self.db.set_active(name)
        log.info("Profile %s saved for user %s", name, user.login)
        return user

    def profiles(self) -> list[dict]:
        return [{k: v for k, v in p.items() if k != "token"} for p in self.db.list_profiles()]

    def switch(self, name: str) -> None:
        self.db.set_active(name)

    def remove(self, name: str) -> bool:
        return self.db.delete_profile(name)

    def sign_out(self) -> None:
        self.db.set_active(None)
