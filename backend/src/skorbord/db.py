"""SQLite access (stdlib sqlite3) with PRAGMA user_version migrations."""

import sqlite3
from pathlib import Path


class Rebuild(str):
    """A migration that rebuilds a table (SQLite can't drop NOT NULL in place). It runs with
    foreign keys off, as SQLite's ALTER TABLE docs prescribe, and must leave none broken."""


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
    # 2: game scope. Migration 1's tables were never written in production, so drop them.
    """
    DROP TABLE submissions;
    DROP TABLE players;
    DROP TABLE state;

    CREATE TABLE games (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        admin_token TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    );

    CREATE TABLE teams (
        id TEXT PRIMARY KEY,
        game_id TEXT NOT NULL REFERENCES games(id),
        name TEXT NOT NULL,
        color TEXT NOT NULL,
        invite_code TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        UNIQUE (game_id, name COLLATE NOCASE)
    );

    CREATE TABLE players (
        id TEXT PRIMARY KEY,
        game_id TEXT NOT NULL REFERENCES games(id),
        team_id TEXT NOT NULL REFERENCES teams(id),
        name TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        UNIQUE (game_id, name COLLATE NOCASE)
    );

    CREATE TABLE submissions (
        id TEXT PRIMARY KEY,
        game_id TEXT NOT NULL REFERENCES games(id),
        player_id TEXT NOT NULL REFERENCES players(id),
        team_id TEXT NOT NULL REFERENCES teams(id),
        challenge_id TEXT NOT NULL,
        answer TEXT,
        photo_path TEXT,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'approved', 'rejected', 'winner')),
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_submissions_game_challenge_created
        ON submissions (game_id, challenge_id, created_at);

    CREATE TABLE game_state (
        game_id TEXT NOT NULL REFERENCES games(id),
        key TEXT NOT NULL,
        value TEXT NOT NULL,  -- JSON
        PRIMARY KEY (game_id, key)
    );
    """,
    # 3: LLM judgements of text answers (a verdict is a fact that happened, stored once).
    """
    CREATE TABLE judgements (
        submission_id TEXT PRIMARY KEY REFERENCES submissions(id),
        verdict TEXT NOT NULL CHECK (verdict IN ('correct', 'incorrect', 'unsure', 'error')),
        reason TEXT,
        model TEXT,
        created_at TEXT NOT NULL
    );
    """,
    # 4: catalogue-backed verdicts: the IKEA item an answer was matched to and, for price
    # hunts, the price that counts. Like the verdict, stored once.
    """
    ALTER TABLE judgements ADD COLUMN item_no TEXT;
    ALTER TABLE judgements ADD COLUMN price_gbp REAL;
    """,
    # 5: a photo the judge couldn't read (e.g. a blurry price tag): the team is asked to take it
    # again instead of it going to the host.
    """
    ALTER TABLE judgements ADD COLUMN retake INTEGER NOT NULL DEFAULT 0;
    """,
    # 6: hints a team asked for (each costs points), extra photos of a submission (the first
    # stays in submissions.photo_path), and the catalogue number a verdict scored with (a
    # guess's target, a price hunt's saving).
    """
    CREATE TABLE hints (
        game_id TEXT NOT NULL REFERENCES games(id),
        team_id TEXT NOT NULL REFERENCES teams(id),
        challenge_id TEXT NOT NULL,
        player_id TEXT NOT NULL REFERENCES players(id),
        created_at TEXT NOT NULL,
        PRIMARY KEY (team_id, challenge_id)
    );
    CREATE INDEX idx_hints_game ON hints (game_id);

    CREATE TABLE submission_photos (
        submission_id TEXT NOT NULL REFERENCES submissions(id),
        seq INTEGER NOT NULL,  -- 1, 2, ...: photo 0 is submissions.photo_path
        photo_path TEXT NOT NULL,
        PRIMARY KEY (submission_id, seq)
    );

    ALTER TABLE judgements ADD COLUMN value REAL;
    """,
    # 7: points the host gave or took for a reason (a mistake, a great photo). A decision that
    # happened, like a verdict; totals stay derived.
    """
    CREATE TABLE adjustments (
        id TEXT PRIMARY KEY,
        game_id TEXT NOT NULL REFERENCES games(id),
        team_id TEXT NOT NULL REFERENCES teams(id),
        points INTEGER NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_adjustments_game ON adjustments (game_id);
    """,
    # 8: a phone's own id for a join or an answer, so a resend after a lost reply returns what
    # was stored instead of a second player (or a "name taken") or a duplicate answer.
    """
    ALTER TABLE players ADD COLUMN request_id TEXT;
    CREATE UNIQUE INDEX idx_players_request ON players (game_id, request_id)
        WHERE request_id IS NOT NULL;
    ALTER TABLE submissions ADD COLUMN request_id TEXT;
    CREATE UNIQUE INDEX idx_submissions_request ON submissions (player_id, request_id)
        WHERE request_id IS NOT NULL;
    """,
    # 9: players organise their own teams. A game has one short join code (games made before
    # this get a hex one), a player can be in no team yet, and teams.invite_code is unused.
    Rebuild("""
    ALTER TABLE games ADD COLUMN join_code TEXT;
    UPDATE games SET join_code = upper(substr(hex(randomblob(3)), 1, 6));
    CREATE UNIQUE INDEX idx_games_join_code ON games (join_code);

    CREATE TABLE players_new (
        id TEXT PRIMARY KEY,
        game_id TEXT NOT NULL REFERENCES games(id),
        team_id TEXT REFERENCES teams(id),
        name TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        request_id TEXT,
        UNIQUE (game_id, name COLLATE NOCASE)
    );
    INSERT INTO players_new (id, game_id, team_id, name, token, created_at, request_id)
        SELECT id, game_id, team_id, name, token, created_at, request_id FROM players;
    DROP TABLE players;
    ALTER TABLE players_new RENAME TO players;
    CREATE UNIQUE INDEX idx_players_request ON players (game_id, request_id)
        WHERE request_id IS NOT NULL;
    """),
    # 10: how many model calls a verdict took (a price tag can take two reads and a photo
    # check), so a game's judge budget is counted from what happened, across restarts.
    """
    ALTER TABLE judgements ADD COLUMN calls INTEGER NOT NULL DEFAULT 0;
    """,
]


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection with WAL, foreign keys and Row factory.

    The app shares one connection, used only from the event loop thread (async endpoints and
    dependencies). `check_same_thread=False` is for tests that read it from their own thread.
    """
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
        rebuild = isinstance(sql, Rebuild)
        if rebuild:
            conn.execute("PRAGMA foreign_keys = OFF")  # a no-op inside a transaction
        try:
            body = sql.rstrip().removesuffix(";")
            conn.executescript(f"BEGIN;\n{body};\nPRAGMA user_version = {version};")
            if rebuild and conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise sqlite3.IntegrityError(f"Migration {version} broke a foreign key.")
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            if rebuild:
                conn.execute("PRAGMA foreign_keys = ON")
    version_now: int = conn.execute("PRAGMA user_version").fetchone()[0]
    return version_now
