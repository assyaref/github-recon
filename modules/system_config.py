"""MODULE 15 — SYSTEM CONFIGURATION: application settings, storage and session."""
from __future__ import annotations

import platform
import time
from pathlib import Path

from config.settings import API_URL, DATA_DIR, DB_PATH, LOG_DIR
from core.context import AppContext
from core.security import STORAGE_BACKEND
from ui.components import (GoBack, ask, ask_int, confirm, console, error, header, info, kv_panel, ok, pause)
from ui.menu import select_menu
from utils.helpers import format_duration

MENU = [
    ("01", "APPLICATION SETTINGS"),
    ("02", "SESSION & STORAGE"),
    ("03", "CLEAR REPOSITORY CACHE"),
    ("04", "RESET DISCOVERED STATISTICS"),
    ("00", "BACK"),
]


def app_settings(ctx: AppContext) -> None:
    s = ctx.settings
    console.print(kv_panel("CURRENT SETTINGS", [
        ("MAX RESULTS", s.max_results), ("FILE PREVIEW LIMIT", f"{s.max_file_size_kb} KB"),
        ("PREVIEW LINES", s.max_preview_lines), ("ANIMATIONS", "on" if s.animations else "off"),
        ("EXPORT DIRECTORY", s.export_dir),
    ]))
    info("Press ENTER to keep a value.")
    s.max_results = ask_int("Max results per search (1-1000)", s.max_results, 1, 1000) or s.max_results
    s.max_file_size_kb = ask_int("File preview limit KB (1-5120)", s.max_file_size_kb, 1, 5120) or s.max_file_size_kb
    s.max_preview_lines = ask_int("Preview lines (20-5000)", s.max_preview_lines, 20, 5000) or s.max_preview_lines
    s.animations = confirm("Enable animations?", s.animations)
    new_dir = ask("Export directory", s.export_dir)
    if new_dir and new_dir != s.export_dir:
        try:
            path = Path(new_dir).expanduser()
            path.mkdir(parents=True, exist_ok=True)
            s.export_dir = str(path.resolve())
        except OSError as exc:
            error(f"Cannot use that directory: {exc}")
    ctx.save_settings()
    ok("Settings saved.")


def session_info(ctx: AppContext) -> None:
    stats = ctx.db.stats()
    console.print(kv_panel("SESSION & STORAGE", [
        ("OPERATOR", ctx.username or "guest"),
        ("SESSION UPTIME", format_duration(time.time() - ctx.started_at)),
        ("API REQUESTS (SESSION)", ctx.client.monitor.total_requests),
        ("LAST RESULT SET", f"{ctx.last_result.label} ({len(ctx.last_result.records)})" if ctx.last_result else "—"),
        ("API ENDPOINT", API_URL),
        ("DATA DIRECTORY", str(DATA_DIR)),
        ("DATABASE", f"{DB_PATH}  ({stats['total']} repos · {stats['searches']} searches)"),
        ("LOG FILE", str(LOG_DIR / "recon.log")),
        ("TOKEN STORAGE", STORAGE_BACKEND),
        ("PYTHON / OS", f"{platform.python_version()} · {platform.system()} {platform.release()}"),
    ]))


def screen(ctx: AppContext) -> None:
    while True:
        console.clear()
        header("15", "SYSTEM CONFIGURATION", "Application settings, storage locations and session state.")
        code = select_menu(MENU, "CONFIGURATION", columns=1)
        if code == "00":
            return
        try:
            if code == "01":
                app_settings(ctx)
            elif code == "02":
                session_info(ctx)
            elif code == "03":
                ctx.invalidate_cache()
                ok("Repository inventory cache cleared; it reloads on the next dashboard refresh.")
            elif code == "04":
                if confirm("Delete all discovered-repository statistics? (search history is kept)", False):
                    ok(f"{ctx.db.clear_discovered()} repository records removed.")
        except GoBack:
            continue  # back to the configuration menu
        pause("Press ENTER to continue")
