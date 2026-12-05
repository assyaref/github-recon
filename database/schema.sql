-- ASSYAREF.DEV | GITHUB RECON v2.0.0 — local intelligence store (SQLite)
-- Tokens are stored encrypted (Windows DPAPI); never in plain text.

CREATE TABLE IF NOT EXISTS profiles (
    name        TEXT PRIMARY KEY,
    username    TEXT,
    token       TEXT NOT NULL,
    active      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Every search / lookup the operator runs.
CREATE TABLE IF NOT EXISTS history (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       TEXT NOT NULL,
    module   TEXT NOT NULL,
    query    TEXT,
    results  INTEGER
);

-- Repositories actually returned by the GitHub API in this installation.
-- Dashboard statistics are computed from this table (never fabricated).
CREATE TABLE IF NOT EXISTS discovered_repos (
    full_name   TEXT PRIMARY KEY COLLATE NOCASE,
    owner       TEXT NOT NULL,
    owner_type  TEXT,
    private     INTEGER NOT NULL DEFAULT 0,
    language    TEXT,
    stars       INTEGER NOT NULL DEFAULT 0,
    forks       INTEGER NOT NULL DEFAULT 0,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_module ON history(module);
CREATE INDEX IF NOT EXISTS idx_discovered_owner ON discovered_repos(owner);
