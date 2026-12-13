"""SQL queries for games, teams, players and per-game state. Callers pass a connection."""

import secrets
import sqlite3
import string
from collections.abc import Sequence
from datetime import datetime

from skorbord.clock import to_iso

_SLUG_ALPHABET = string.ascii_lowercase + string.digits
# Join codes are read off a screen and typed on a phone: no 0/O, 1/I/L, 2/Z, 5/S, 8/B.
JOIN_ALPHABET = "ACDEFGHJKMNPQRTUVWXY34679"
JOIN_CODE_LENGTH = 6


def new_id() -> str:
    return "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(8))


# --- games -------------------------------------------------------------------


def new_join_code(conn: sqlite3.Connection) -> str:
    """A join code no game has (25^6 of them: a clash is rare, so just draw again)."""
    while True:
        code = "".join(secrets.choice(JOIN_ALPHABET) for _ in range(JOIN_CODE_LENGTH))
        if get_game_by_code(conn, code) is None:
            return code


def create_game(conn: sqlite3.Connection, title: str, now: datetime) -> tuple[str, str]:
    game_id, admin_token = new_id(), secrets.token_urlsafe(24)
    conn.execute(
        "INSERT INTO games (id, title, admin_token, join_code, created_at) VALUES (?,?,?,?,?)",
        (game_id, title, admin_token, new_join_code(conn), to_iso(now)),
    )
    return game_id, admin_token


def get_game_by_code(conn: sqlite3.Connection, join_code: str) -> sqlite3.Row | None:
    """The game with this join code, typed in any case."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM games WHERE join_code = ?", (join_code.strip().upper(),)
    ).fetchone()
    return row


def get_game(conn: sqlite3.Connection, game_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM games WHERE id = ?", (game_id,)
    ).fetchone()
    return row


_IN_GAME = "SELECT id FROM submissions WHERE game_id = ?"


def game_photo_names(conn: sqlite3.Connection, game_id: str) -> list[str]:
    """The names of every photo file the game's submissions point at."""
    rows = conn.execute(
        "SELECT photo_path FROM submissions WHERE game_id = ? AND photo_path IS NOT NULL"
        f" UNION ALL SELECT photo_path FROM submission_photos WHERE submission_id IN ({_IN_GAME})",
        (game_id, game_id),
    )
    return [r["photo_path"] for r in rows]


def all_photo_names(conn: sqlite3.Connection) -> set[str]:
    """Every photo file any submission points at, in any game."""
    rows = conn.execute(
        "SELECT photo_path FROM submissions WHERE photo_path IS NOT NULL"
        " UNION SELECT photo_path FROM submission_photos"
    )
    return {r["photo_path"] for r in rows}


def count_games(conn: sqlite3.Connection) -> int:
    count: int = conn.execute("SELECT count(*) FROM games").fetchone()[0]
    return count


def count_in_game(conn: sqlite3.Connection, table: str, game_id: str) -> int:
    """How many teams, players or submissions the game has (for its limits)."""
    assert table in ("teams", "players", "submissions")
    count: int = conn.execute(
        f"SELECT count(*) FROM {table} WHERE game_id = ?", (game_id,)
    ).fetchone()[0]
    return count


def idle_game_ids(conn: sqlite3.Connection, before: datetime) -> list[str]:
    """Games where nothing has happened since `before`: no one joined, started a round, made
    a team, answered, took a hint or got points. Timestamps are ISO strings in one format, so
    they compare as text."""
    latest = ", ".join(
        f"coalesce((SELECT max({col}) FROM {table} WHERE game_id = g.id{where}), '')"
        for table, col, where in (
            ("teams", "created_at", ""),
            ("players", "created_at", ""),
            ("submissions", "created_at", ""),
            ("hints", "created_at", ""),
            ("adjustments", "created_at", ""),
            # Round start and end times (`round.<id>.started_at`), not the minutes added.
            ("game_state", "value", " AND key LIKE '%!_at' ESCAPE '!'"),
        )
    )
    rows = conn.execute(
        f"SELECT id FROM games g WHERE max(g.created_at, {latest}) < ? ORDER BY created_at",
        (to_iso(before),),
    )
    return [r["id"] for r in rows]


def delete_game(conn: sqlite3.Connection, game_id: str) -> list[str]:
    """Delete a game and everything that happened in it, in one transaction. Returns the names
    of its photo files, for the caller to remove from disk."""
    names = game_photo_names(conn, game_id)
    conn.execute("BEGIN")
    try:
        for table in ("judgements", "submission_photos"):
            conn.execute(f"DELETE FROM {table} WHERE submission_id IN ({_IN_GAME})", (game_id,))
        for table in ("hints", "adjustments", "submissions", "game_state", "players", "teams"):
            conn.execute(f"DELETE FROM {table} WHERE game_id = ?", (game_id,))
        conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return names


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
    """teams.invite_code is NOT NULL but unused since players join the game, not a team (see
    migration 9): a random value that is never shown."""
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


def team_has_history(conn: sqlite3.Connection, team_id: str) -> bool:
    """Whether the team ever answered or took a hint: then it stays, players or not."""
    row = conn.execute(
        "SELECT 1 FROM submissions WHERE team_id = ? UNION ALL"
        " SELECT 1 FROM hints WHERE team_id = ? LIMIT 1",
        (team_id, team_id),
    ).fetchone()
    return row is not None


def team_is_unused(conn: sqlite3.Connection, team_id: str) -> bool:
    """No players, no answers, no hints, no points from the host: nothing would miss it."""
    row = conn.execute(
        "SELECT 1 FROM players WHERE team_id = ? UNION ALL"
        " SELECT 1 FROM adjustments WHERE team_id = ? LIMIT 1",
        (team_id, team_id),
    ).fetchone()
    return row is None and not team_has_history(conn, team_id)


def delete_team(conn: sqlite3.Connection, team_id: str) -> None:
    """Delete a team (callers check it has no players and no history) and its adjustments."""
    conn.execute("DELETE FROM adjustments WHERE team_id = ?", (team_id,))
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
    conn: sqlite3.Connection,
    game_id: str,
    team_id: str | None,
    name: str,
    now: datetime,
    request_id: str | None = None,
) -> sqlite3.Row:
    player_id, token = new_id(), secrets.token_urlsafe(24)
    conn.execute(
        "INSERT INTO players (id, game_id, team_id, name, token, created_at, request_id)"
        " VALUES (?,?,?,?,?,?,?)",
        (player_id, game_id, team_id, name, token, to_iso(now), request_id),
    )
    player = get_player(conn, game_id, player_id)
    assert player is not None
    return player


def get_player_by_request(
    conn: sqlite3.Connection, game_id: str, request_id: str
) -> sqlite3.Row | None:
    """The player a join with this request id created (a resend after a lost reply)."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM players WHERE game_id = ? AND request_id = ?", (game_id, request_id)
    ).fetchone()
    return row


def set_player_team(conn: sqlite3.Connection, player_id: str, team_id: str) -> None:
    conn.execute("UPDATE players SET team_id = ? WHERE id = ?", (team_id, player_id))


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
    answer: str | None,
    now: datetime,
    photo_path: str | None = None,
    extra_photos: Sequence[str] = (),
    request_id: str | None = None,
) -> sqlite3.Row:
    submission_id = new_id()
    conn.execute(
        "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, answer,"
        " photo_path, status, created_at, request_id) VALUES (?,?,?,?,?,?,?,'pending',?,?)",
        (
            submission_id,
            game_id,
            player_id,
            team_id,
            challenge_id,
            answer,
            photo_path,
            to_iso(now),
            request_id,
        ),
    )
    conn.executemany(
        "INSERT INTO submission_photos (submission_id, seq, photo_path) VALUES (?,?,?)",
        [(submission_id, seq, path) for seq, path in enumerate(extra_photos, start=1)],
    )
    row: sqlite3.Row = conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.id = ?", (submission_id,)
    ).fetchone()
    return row


def get_submission_by_request(
    conn: sqlite3.Connection, player_id: str, request_id: str | None
) -> sqlite3.Row | None:
    """The submission a send with this request id stored (a resend after a lost reply)."""
    if request_id is None:
        return None
    row: sqlite3.Row | None = conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.player_id = ? AND s.request_id = ?",
        (player_id, request_id),
    ).fetchone()
    return row


def get_team_submission(
    conn: sqlite3.Connection, game_id: str, team_id: str, challenge_id: str
) -> sqlite3.Row | None:
    """The team's latest submission for a challenge (earlier ones were rejected photos)."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM submissions WHERE game_id = ? AND team_id = ? AND challenge_id = ?"
        " ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (game_id, team_id, challenge_id),
    ).fetchone()
    return row


def count_attempts(conn: sqlite3.Connection, game_id: str, team_id: str, challenge_id: str) -> int:
    count: int = conn.execute(
        "SELECT count(*) FROM submissions WHERE game_id = ? AND team_id = ? AND challenge_id = ?",
        (game_id, team_id, challenge_id),
    ).fetchone()[0]
    return count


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


def get_submission(
    conn: sqlite3.Connection, game_id: str, submission_id: str
) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.game_id = ? AND s.id = ?", (game_id, submission_id)
    ).fetchone()
    return row


def list_submissions_with_names(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.game_id = ? ORDER BY s.created_at, s.rowid", (game_id,)
    ).fetchall()


def list_submissions_newest_first(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"{_SUBMISSION_WITH_NAME} WHERE s.game_id = ? ORDER BY s.created_at DESC, s.rowid DESC",
        (game_id,),
    ).fetchall()


def photo_paths(conn: sqlite3.Connection, submission: sqlite3.Row) -> list[str]:
    """Every photo of a submission in upload order (none for a text answer)."""
    if submission["photo_path"] is None:
        return []
    extra = conn.execute(
        "SELECT photo_path FROM submission_photos WHERE submission_id = ? ORDER BY seq",
        (submission["id"],),
    )
    return [submission["photo_path"], *(r["photo_path"] for r in extra)]


def extra_photos_by_submission(conn: sqlite3.Connection, game_id: str) -> dict[str, list[str]]:
    rows = conn.execute(
        "SELECT p.submission_id, p.photo_path FROM submission_photos p"
        " JOIN submissions s ON s.id = p.submission_id WHERE s.game_id = ?"
        " ORDER BY p.submission_id, p.seq",
        (game_id,),
    )
    grouped: dict[str, list[str]] = {}
    for r in rows:
        grouped.setdefault(r["submission_id"], []).append(r["photo_path"])
    return grouped


def set_submission_status(conn: sqlite3.Connection, submission_id: str, status: str) -> None:
    conn.execute("UPDATE submissions SET status = ? WHERE id = ?", (status, submission_id))


def list_unjudged_submissions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Undecided submissions (any game) that have no judgement yet, oldest first."""
    return conn.execute(
        "SELECT s.* FROM submissions s LEFT JOIN judgements j ON j.submission_id = s.id"
        " WHERE j.submission_id IS NULL AND s.status = 'pending'"
        " ORDER BY s.created_at, s.rowid"
    ).fetchall()


# --- judgements --------------------------------------------------------------


def insert_judgement(
    conn: sqlite3.Connection,
    submission_id: str,
    verdict: str,
    reason: str,
    model: str,
    now: datetime,
    item_no: str | None = None,
    price_gbp: float | None = None,
    retake: bool = False,
    value: float | None = None,
    calls: int = 0,
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO judgements (submission_id, verdict, reason, model, created_at,"
        " item_no, price_gbp, retake, value, calls) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            submission_id,
            verdict,
            reason,
            model,
            to_iso(now),
            item_no,
            price_gbp,
            int(retake),
            value,
            calls,
        ),
    )


def get_judgement(conn: sqlite3.Connection, submission_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM judgements WHERE submission_id = ?", (submission_id,)
    ).fetchone()
    return row


def count_model_calls(conn: sqlite3.Connection, game_id: str) -> int:
    """How many times the model was called to judge this game's answers."""
    total: int = conn.execute(
        "SELECT coalesce(sum(j.calls), 0) FROM judgements j"
        " JOIN submissions s ON s.id = j.submission_id WHERE s.game_id = ?",
        (game_id,),
    ).fetchone()[0]
    return total


def earlier_verdicts(conn: sqlite3.Connection, submission: sqlite3.Row) -> list[sqlite3.Row]:
    """The team's earlier answers to the same challenge that have a verdict, newest first,
    with the verdict's columns (and the answer as `answer`)."""
    return conn.execute(
        "SELECT j.*, s.answer, s.status FROM submissions s"
        " JOIN judgements j ON j.submission_id = s.id"
        " WHERE s.game_id = ? AND s.team_id = ? AND s.challenge_id = ? AND s.id != ?"
        " ORDER BY s.created_at DESC, s.rowid DESC",
        (
            submission["game_id"],
            submission["team_id"],
            submission["challenge_id"],
            submission["id"],
        ),
    ).fetchall()


def judgements_by_submission(conn: sqlite3.Connection, game_id: str) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        "SELECT j.* FROM judgements j JOIN submissions s ON s.id = j.submission_id"
        " WHERE s.game_id = ?",
        (game_id,),
    )
    return {r["submission_id"]: r for r in rows}


# --- hints -------------------------------------------------------------------


def insert_hint(
    conn: sqlite3.Connection,
    game_id: str,
    team_id: str,
    challenge_id: str,
    player_id: str,
    now: datetime,
) -> None:
    """Record that a team took a challenge's hint (once: asking again changes nothing)."""
    conn.execute(
        "INSERT OR IGNORE INTO hints (game_id, team_id, challenge_id, player_id, created_at)"
        " VALUES (?,?,?,?,?)",
        (game_id, team_id, challenge_id, player_id, to_iso(now)),
    )


def list_hints(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT h.*, p.name AS player_name FROM hints h JOIN players p ON p.id = h.player_id"
        " WHERE h.game_id = ? ORDER BY h.created_at, h.rowid",
        (game_id,),
    ).fetchall()


# --- host point adjustments --------------------------------------------------


def insert_adjustment(
    conn: sqlite3.Connection, game_id: str, team_id: str, points: int, reason: str, now: datetime
) -> sqlite3.Row:
    adjustment_id = new_id()
    conn.execute(
        "INSERT INTO adjustments (id, game_id, team_id, points, reason, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (adjustment_id, game_id, team_id, points, reason, to_iso(now)),
    )
    row: sqlite3.Row = conn.execute(
        "SELECT * FROM adjustments WHERE id = ?", (adjustment_id,)
    ).fetchone()
    return row


def list_adjustments(conn: sqlite3.Connection, game_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM adjustments WHERE game_id = ? ORDER BY created_at, rowid", (game_id,)
    ).fetchall()


def delete_adjustment(conn: sqlite3.Connection, game_id: str, adjustment_id: str) -> bool:
    """Delete one of the game's adjustments; False if there was no such adjustment."""
    cur = conn.execute(
        "DELETE FROM adjustments WHERE game_id = ? AND id = ?", (game_id, adjustment_id)
    )
    return cur.rowcount > 0
