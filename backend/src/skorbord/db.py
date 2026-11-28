"""SQLite access (stdlib sqlite3) with PRAGMA user_version migrations."""

import sqlite3
from pathlib import Path

# Append-only: never edit an applied migration, add a new one at the end.
MIGRATIONS: list[str] = [
    """
    CREATE TABLE players (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        team_id TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        UNIQUE (team_id, name COLLATE NOCASE)
    );

    CREATE TABLE submissions (
        id TEXT PRIMARY KEY,
        player_id TEXT NOT NULL REFERENCES players(id),
        team_id TEXT NOT NULL,
        challenge_id TEXT NOT NULL,
        answer TEXT,
        photo_path TEXT,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'approved', 'rejected', 'winner')),
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_submissions_challenge_created ON submissions (challenge_id, created_at);

    CREATE TABLE state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL  -- JSON
    );
    """,
]


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection with WAL, foreign keys and Row factory."""
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection, migrations: list[str] | None = None) -> int:
    """Apply pending migrations in order; returns the resulting user_version."""
    steps = MIGRATIONS if migrations is None else migrations
    current: int = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, sql in enumerate(steps[current:], start=current + 1):
        try:
            body = sql.rstrip().removesuffix(";")
            conn.executescript(f"BEGIN;\n{body};\nPRAGMA user_version = {version};\nCOMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    version_now: int = conn.execute("PRAGMA user_version").fetchone()[0]
    return version_now
