import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from skorbord import db

NOW = "2026-01-01T00:00:00Z"


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "t.db")
    db.migrate(c)
    yield c
    c.close()


@pytest.fixture
def raw(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "t.db")
    yield c
    c.close()


def add_player(
    c: sqlite3.Connection, id_: str = "p1", name: str = "Ann", team: str = "red"
) -> None:
    c.execute(
        "INSERT INTO players (id, name, team_id, token, created_at) VALUES (?,?,?,?,?)",
        (id_, name, team, f"tok-{id_}", NOW),
    )


def test_pragmas(conn: sqlite3.Connection) -> None:
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_user_version_and_idempotent(raw: sqlite3.Connection) -> None:
    c = raw
    assert db.migrate(c) == len(db.MIGRATIONS)
    assert db.migrate(c) == len(db.MIGRATIONS)
    assert c.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)


def test_incremental_migrations(raw: sqlite3.Connection) -> None:
    c = raw
    assert db.migrate(c, ["CREATE TABLE a (x)"]) == 1
    assert db.migrate(c, ["CREATE TABLE a (x)", "CREATE TABLE b (y)"]) == 2
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"a", "b"} <= tables


def test_failed_migration_rolls_back(raw: sqlite3.Connection) -> None:
    c = raw
    with pytest.raises(sqlite3.OperationalError):
        db.migrate(c, ["CREATE TABLE a (x); CREATE TABLE a (x);"])
    assert c.execute("PRAGMA user_version").fetchone()[0] == 0
    assert c.execute("SELECT count(*) FROM sqlite_master WHERE name='a'").fetchone()[0] == 0


def test_tables_exist(conn: sqlite3.Connection) -> None:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"players", "submissions", "state"} <= tables


def test_player_name_unique_per_team_case_insensitive(conn: sqlite3.Connection) -> None:
    add_player(conn, "p1", "Ann", "red")
    with pytest.raises(sqlite3.IntegrityError):
        add_player(conn, "p2", "ANN", "red")
    add_player(conn, "p3", "Ann", "blue")  # same name, other team is fine


def test_player_token_unique(conn: sqlite3.Connection) -> None:
    add_player(conn, "p1", "Ann")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO players (id, name, team_id, token, created_at) VALUES (?,?,?,?,?)",
            ("p2", "Bob", "red", "tok-p1", NOW),
        )


def insert_submission(c: sqlite3.Connection, id_: str, player: str, status: str | None) -> None:
    if status is None:
        c.execute(
            "INSERT INTO submissions (id, player_id, team_id, challenge_id, created_at)"
            " VALUES (?,?,?,?,?)",
            (id_, player, "red", "c1", NOW),
        )
    else:
        c.execute(
            "INSERT INTO submissions (id, player_id, team_id, challenge_id, status, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (id_, player, "red", "c1", status, NOW),
        )


def test_submission_defaults_and_status_check(conn: sqlite3.Connection) -> None:
    add_player(conn)
    insert_submission(conn, "s1", "p1", None)
    assert conn.execute("SELECT status FROM submissions").fetchone()[0] == "pending"
    for ok in ("approved", "rejected", "winner"):
        insert_submission(conn, f"s-{ok}", "p1", ok)
    with pytest.raises(sqlite3.IntegrityError):
        insert_submission(conn, "bad", "p1", "nonsense")


def test_submission_requires_existing_player(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_submission(conn, "s1", "ghost", None)


def test_submission_index_exists(conn: sqlite3.Connection) -> None:
    names = {r[1] for r in conn.execute("PRAGMA index_list(submissions)")}
    assert "idx_submissions_challenge_created" in names


def test_state_kv(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO state VALUES ('k', '{\"a\": 1}')")
    assert conn.execute("SELECT value FROM state WHERE key='k'").fetchone()[0] == '{"a": 1}'
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO state VALUES ('k', '{}')")
