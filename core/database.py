"""SQLite persistence: account profiles, settings and search history."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"



def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        try:  # owner-only permissions where the OS supports it
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def _exec(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with closing(self._connect()) as con, con:
            return con.execute(sql, params).fetchall()

    # ------------------------------------------------------------ profiles
    def upsert_profile(self, name: str, username: str, token_enc: str) -> None:
        self._exec(
            "INSERT INTO profiles(name, username, token, active, created_at) VALUES(?,?,?,0,?) "
            "ON CONFLICT(name) DO UPDATE SET username=excluded.username, token=excluded.token",
            (name, username, token_enc, _now()),
        )

    def list_profiles(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._exec("SELECT * FROM profiles ORDER BY name")]

    def get_profile(self, name: str) -> dict[str, Any] | None:
        rows = self._exec("SELECT * FROM profiles WHERE name=?", (name,))
        return dict(rows[0]) if rows else None

    def get_active_profile(self) -> dict[str, Any] | None:
        rows = self._exec("SELECT * FROM profiles WHERE active=1 LIMIT 1")
        return dict(rows[0]) if rows else None

    def set_active(self, name: str | None) -> None:
        with closing(self._connect()) as con, con:
            con.execute("UPDATE profiles SET active=0")
            if name:
                cur = con.execute("UPDATE profiles SET active=1 WHERE name=?", (name,))
                if cur.rowcount == 0:
                    raise KeyError(name)

    def delete_profile(self, name: str) -> bool:
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM profiles WHERE name=?", (name,)).rowcount > 0

    # ------------------------------------------------------------ settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        rows = self._exec("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        self._exec(
            "INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )

    # ------------------------------------------------------------- history
    def add_history(self, module: str, query: str, results: int) -> None:
        self._exec("INSERT INTO history(ts, module, query, results) VALUES(?,?,?,?)",
                   (_now(), module, query, results))

    def list_history(self, limit: int = 20) -> list[dict[str, Any]]:
        return [dict(r) for r in self._exec("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,))]

    def clear_history(self) -> int:
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM history").rowcount

    def history_modules(self) -> list[str]:
        return [r["module"] for r in self._exec("SELECT DISTINCT module FROM history ORDER BY module")]

    def search_history(self, module: str | None = None, text: str | None = None,
                       limit: int = 50) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM history WHERE 1=1", []
        if module:
            sql += " AND module=?"
            params.append(module)
        if text:
            sql += " AND query LIKE ?"
            params.append(f"%{text}%")
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self._exec(sql, tuple(params))]

    # ------------------------------------------------- discovered repos
    def record_repos(self, records: list[dict[str, Any]]) -> int:
        """Upsert repositories returned by the API (records from Repository.to_record())."""
        rows = [(r["full_name"], r.get("owner") or r["full_name"].split("/")[0], r.get("owner_type"),
                 1 if r.get("visibility") in ("private", "internal") else 0, r.get("language") or None,
                 int(r.get("stars") or 0), int(r.get("forks") or 0), _now(), _now())
                for r in records if r.get("full_name") and "visibility" in r]
        if not rows:
            return 0
        with closing(self._connect()) as con, con:
            con.executemany(
                "INSERT INTO discovered_repos(full_name, owner, owner_type, private, language, stars, forks, "
                "first_seen, last_seen) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(full_name) DO UPDATE SET "
                "owner_type=excluded.owner_type, private=excluded.private, language=excluded.language, "
                "stars=excluded.stars, forks=excluded.forks, last_seen=excluded.last_seen", rows)
        return len(rows)

    def stats(self) -> dict[str, Any]:
        r = self._exec(
            "SELECT COUNT(*) AS total, COALESCE(SUM(private=0),0) AS public, COALESCE(SUM(private=1),0) AS private, "
            "COALESCE(SUM(stars),0) AS stars, COALESCE(SUM(forks),0) AS forks, "
            "COUNT(DISTINCT language) AS languages, "
            "COUNT(DISTINCT CASE WHEN owner_type='Organization' THEN lower(owner) END) AS orgs "
            "FROM discovered_repos")[0]
        h = self._exec("SELECT COUNT(*) AS searches, COALESCE(SUM(results),0) AS results FROM history")[0]
        return dict(r) | dict(h)

    def language_distribution(self, limit: int = 20) -> list[tuple[str, int]]:
        rows = self._exec("SELECT language, COUNT(*) AS n FROM discovered_repos WHERE language IS NOT NULL "
                          "GROUP BY language ORDER BY n DESC, language LIMIT ?", (limit,))
        return [(row["language"], row["n"]) for row in rows]

    def clear_discovered(self) -> int:
        with closing(self._connect()) as con, con:
            return con.execute("DELETE FROM discovered_repos").rowcount
