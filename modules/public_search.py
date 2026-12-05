"""MODULE 02 — PUBLIC REPOSITORY SEARCH (works without a token).

Same engine as the global search, pinned to `is:public`.
"""
from __future__ import annotations

from core.context import AppContext
from core.models import Repository
from modules.global_search import (SearchCriteria, build_query, collect_criteria,  # noqa: F401
                                   has_search_term, keyword_loop, run_search)
from modules.global_search import search as _search
from ui.components import header


def search(ctx: AppContext, c: SearchCriteria, limit: int) -> tuple[list[Repository], int, bool, str]:
    c.visibility = "public"
    return _search(ctx, c, limit)


def screen(ctx: AppContext) -> None:
    header("02", "PUBLIC REPOSITORY SEARCH",
           "Public repositories of any developer or organization worldwide. No token required.")
    keyword_loop(ctx, "public", "public_search", "PUBLIC REPOSITORIES", allow_visibility=False)
