"""SQL queries for games, teams, players and per-game state. Callers pass a connection."""

import secrets
import sqlite3
import string
from datetime import datetime

from skorbord.clock import to_iso

_SLUG_ALPHABET = string.ascii_lowercase + string.digits


def new_id() -> str:
    return "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(8))


# --- games -------------------------------------------------------------------


def create_game(conn: sqlite3.Connection, title: str, now: datetime) -> tuple[str, str]:
    game_id, admin_token = new_id(), secrets.token_urlsafe(24)
    conn.execute(
        "INSERT INTO games (id, title, admin_token, created_at) VALUES (?,?,?,?)",
        (game_id, title, admin_token, to_iso(now)),
    )
    return game_id, admin_token


def get_game(conn: sqlite3.Connection, game_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM games WHERE id = ?", (game_id,)
    ).fetchone()
    return row


# --- game state (round facts) ------------------------------------------------


def get_state(conn: sqlite3.Connection, game_id: str) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM game_state WHERE game_id = ?", (game_id,))
    return {r["key"]: r["value"] for r in rows}


def set_state(conn: sqlite3.Connection, game_id: str, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO game_state (game_id, key, value) VALUES (?,?,?)"
        " ON CONFLICT (game_id, key) DO UPDATE SET value = excluded.value",
        (game_id, key, value),
    )


# --- teams -------------------------------------------------------------------


def new_invite_code() -> str:
    return secrets.token_urlsafe(9)


def list_teams(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM teams WHERE game_id = ? ORDER BY rowid", (game_id,)
    ).fetchall()


def get_team(conn: sqlite3.Connection, game_id: str, team_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM teams WHERE game_id = ? AND id = ?", (game_id, team_id)
    ).fetchone()
    return row


def get_team_by_invite(conn: sqlite3.Connection, invite_code: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM teams WHERE invite_code = ?", (invite_code,)
    ).fetchone()
    return row


def team_name_taken(
    conn: sqlite3.Connection, game_id: str, name: str, except_team_id: str | None = None
) -> bool:
    row = conn.execute(
        "SELECT 1 FROM teams WHERE game_id = ? AND name = ? COLLATE NOCASE AND id IS NOT ?",
        (game_id, name, except_team_id),
    ).fetchone()
    return row is not None


def insert_team(
    conn: sqlite3.Connection, game_id: str, name: str, color: str, now: datetime
) -> sqlite3.Row:
    team_id = new_id()
    conn.execute(
        "INSERT INTO teams (id, game_id, name, color, invite_code, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (team_id, game_id, name, color, new_invite_code(), to_iso(now)),
    )
    team = get_team(conn, game_id, team_id)
    assert team is not None
    return team


def update_team(conn: sqlite3.Connection, team_id: str, name: str, color: str) -> None:
    conn.execute("UPDATE teams SET name = ?, color = ? WHERE id = ?", (name, color, team_id))


def rotate_invite(conn: sqlite3.Connection, team_id: str) -> None:
    conn.execute("UPDATE teams SET invite_code = ? WHERE id = ?", (new_invite_code(), team_id))


def delete_team(conn: sqlite3.Connection, team_id: str) -> None:
    conn.execute("DELETE FROM teams WHERE id = ?", (team_id,))


# --- players -----------------------------------------------------------------


def list_players(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM players WHERE game_id = ? ORDER BY rowid", (game_id,)
    ).fetchall()


def get_player(conn: sqlite3.Connection, game_id: str, player_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM players WHERE game_id = ? AND id = ?", (game_id, player_id)
    ).fetchone()
    return row


def get_player_by_token(conn: sqlite3.Connection, token: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM players WHERE token = ?", (token,)
    ).fetchone()
    return row


def player_name_taken(conn: sqlite3.Connection, game_id: str, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM players WHERE game_id = ? AND name = ? COLLATE NOCASE", (game_id, name)
    ).fetchone()
    return row is not None


def insert_player(
    conn: sqlite3.Connection, game_id: str, team_id: str, name: str, now: datetime
) -> sqlite3.Row:
    player_id, token = new_id(), secrets.token_urlsafe(24)
    conn.execute(
        "INSERT INTO players (id, game_id, team_id, name, token, created_at) VALUES (?,?,?,?,?,?)",
        (player_id, game_id, team_id, name, token, to_iso(now)),
    )
    player = get_player(conn, game_id, player_id)
    assert player is not None
    return player


def delete_player(conn: sqlite3.Connection, player_id: str) -> None:
    conn.execute("DELETE FROM players WHERE id = ?", (player_id,))


def count_team_players(conn: sqlite3.Connection, team_id: str) -> int:
    count: int = conn.execute(
        "SELECT count(*) FROM players WHERE team_id = ?", (team_id,)
    ).fetchone()[0]
    return count


def count_player_submissions(conn: sqlite3.Connection, player_id: str) -> int:
    count: int = conn.execute(
        "SELECT count(*) FROM submissions WHERE player_id = ?", (player_id,)
    ).fetchone()[0]
    return count


# --- submissions -------------------------------------------------------------

_SUBMISSION_WITH_NAME = (
    "SELECT s.*, p.name AS player_name FROM submissions s JOIN players p ON p.id = s.player_id"
)


def insert_submission(
    conn: sqlite3.Connection,
    game_id: str,
    player_id: str,
    team_id: str,
    challenge_id: str,
    answer: str,
    now: datetime,
) -> sqlite3.Row:
    submission_id = new_id()
    conn.execute(
        "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, answer,"
        " status, created_at) VALUES (?,?,?,?,?,?,'pending',?)",
        (submission_id, game_id, player_id, team_id, challenge_id, answer, to_iso(now)),
    )
    row: sqlite3.Row = conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.id = ?", (submission_id,)
    ).fetchone()
    return row


def get_team_submission(
    conn: sqlite3.Connection, game_id: str, team_id: str, challenge_id: str
) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM submissions WHERE game_id = ? AND team_id = ? AND challenge_id = ?",
        (game_id, team_id, challenge_id),
    ).fetchone()
    return row


def list_submissions(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM submissions WHERE game_id = ? ORDER BY created_at, rowid", (game_id,)
    ).fetchall()


def list_team_submissions(
    conn: sqlite3.Connection, game_id: str, team_id: str
) -> list[sqlite3.Row]:
    return conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.game_id = ? AND s.team_id = ?"
        " ORDER BY s.created_at, s.rowid",
        (game_id, team_id),
    ).fetchall()
