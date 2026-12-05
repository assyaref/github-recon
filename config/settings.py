"""Global configuration for ASSYAREF.DEV | GITHUB RECON."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

APP_NAME = "GITHUB RECON"
BRAND = "ASSYAREF.DEV"
TAGLINE = "GLOBAL GITHUB REPOSITORY INTELLIGENCE & DISCOVERY TERMINAL"
MOTTO = "THINK • SEARCH • ANALYZE • DISCOVER"
DEVELOPER = "ASSYAREF.DEV"
VERSION = "2.0.0"
FOOTER = "SYSTEM DEVELOPED BY ASSYAREF.DEV"

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("RECON_DATA_DIR") or (BASE_DIR / "data"))
DB_PATH = DATA_DIR / "recon.db"
LOG_DIR = DATA_DIR / "logs"
DEFAULT_EXPORT_DIR = BASE_DIR / "exports"

API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com").rstrip("/")
REQUEST_TIMEOUT = int(os.getenv("RECON_TIMEOUT", "30"))
USER_AGENT = f"assyaref-github-recon/{VERSION}"

# Cache lifetime (seconds) for the "accessible repositories" inventory shown on the dashboard.
REPO_CACHE_TTL = 300
# Hard cap so the dashboard inventory never burns through the rate limit on huge accounts.
INVENTORY_CAP = 3000


class AppSettings(BaseModel):
    """User-tunable settings, persisted in SQLite."""

    max_results: int = Field(30, ge=1, le=1000)
    max_file_size_kb: int = Field(512, ge=1, le=5120)
    max_preview_lines: int = Field(400, ge=20, le=5000)
    animations: bool = True
    export_dir: str = str(DEFAULT_EXPORT_DIR)


def env_token() -> str | None:
    """Token supplied through the environment / .env file (never hardcoded)."""
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.getenv(var, "").strip()
        if value:
            return value
    return None


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
