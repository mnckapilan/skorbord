import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest

from skorbord import db, repo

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


def add_game(c: sqlite3.Connection, id_: str = "g1") -> None:
    c.execute(
        "INSERT INTO games (id, title, admin_token, created_at) VALUES (?,?,?,?)",
        (id_, "Game", f"admin-{id_}", NOW),
    )


def add_team(c: sqlite3.Connection, id_: str = "red", game: str = "g1", name: str = "Red") -> None:
    c.execute(
        "INSERT INTO teams (id, game_id, name, color, invite_code, created_at)"
        " VALUES (?,?,?,?,?,?)",
        (id_, game, name, "#ff0000", f"invite-{id_}", NOW),
    )


def add_player(
    c: sqlite3.Connection,
    id_: str = "p1",
    name: str = "Ann",
    team: str | None = "red",
    game: str = "g1",
) -> None:
    c.execute(
        "INSERT INTO players (id, game_id, team_id, name, token, created_at) VALUES (?,?,?,?,?,?)",
        (id_, game, team, name, f"tok-{id_}", NOW),
    )


@pytest.fixture
def seeded(conn: sqlite3.Connection) -> sqlite3.Connection:
    add_game(conn)
    add_team(conn, "red", name="Red")
    add_team(conn, "blue", name="Blue")
    return conn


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
    assert {"games", "teams", "players", "submissions", "game_state"} <= tables
    assert "state" not in tables


def test_game_admin_token_unique(conn: sqlite3.Connection) -> None:
    add_game(conn, "g1")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO games (id, title, admin_token, created_at) VALUES (?,?,?,?)",
            ("g2", "Game", "admin-g1", NOW),
        )


def test_team_requires_game(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        add_team(conn, "red", game="ghost")


def test_team_name_unique_per_game_case_insensitive(seeded: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        add_team(seeded, "red2", name="RED")
    add_game(seeded, "g2")
    add_team(seeded, "red3", game="g2", name="Red")  # other game is fine


def test_team_invite_code_unique(seeded: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO teams (id, game_id, name, color, invite_code, created_at)"
            " VALUES (?,?,?,?,?,?)",
            ("x", "g1", "Other", "#000000", "invite-red", NOW),
        )


def test_player_name_unique_per_game_case_insensitive(seeded: sqlite3.Connection) -> None:
    add_player(seeded, "p1", "Ann", "red")
    with pytest.raises(sqlite3.IntegrityError):
        add_player(seeded, "p2", "ANN", "blue")  # same game, other team: still taken
    add_game(seeded, "g2")
    add_team(seeded, "red2", game="g2", name="Red")
    add_player(seeded, "p3", "Ann", "red2", "g2")  # other game is fine


def test_player_token_unique(seeded: sqlite3.Connection) -> None:
    add_player(seeded, "p1", "Ann")
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO players (id, game_id, team_id, name, token, created_at)"
            " VALUES (?,?,?,?,?,?)",
            ("p2", "g1", "red", "Bob", "tok-p1", NOW),
        )


def test_player_requires_team(seeded: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        add_player(seeded, team="ghost")


def insert_submission(c: sqlite3.Connection, id_: str, player: str, status: str | None) -> None:
    if status is None:
        c.execute(
            "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (id_, "g1", player, "red", "c1", NOW),
        )
    else:
        c.execute(
            "INSERT INTO submissions"
            " (id, game_id, player_id, team_id, challenge_id, status, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (id_, "g1", player, "red", "c1", status, NOW),
        )


def test_submission_defaults_and_status_check(seeded: sqlite3.Connection) -> None:
    add_player(seeded)
    insert_submission(seeded, "s1", "p1", None)
    assert seeded.execute("SELECT status FROM submissions").fetchone()[0] == "pending"
    for ok in ("approved", "rejected", "winner"):
        insert_submission(seeded, f"s-{ok}", "p1", ok)
    with pytest.raises(sqlite3.IntegrityError):
        insert_submission(seeded, "bad", "p1", "nonsense")


def test_submission_requires_existing_player(seeded: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_submission(seeded, "s1", "ghost", None)


def test_submission_index_exists(conn: sqlite3.Connection) -> None:
    names = {r[1] for r in conn.execute("PRAGMA index_list(submissions)")}
    assert "idx_submissions_game_challenge_created" in names


def test_game_state_kv_is_per_game(seeded: sqlite3.Connection) -> None:
    add_game(seeded, "g2")
    seeded.execute("INSERT INTO game_state VALUES ('g1', 'k', '{\"a\": 1}')")
    seeded.execute("INSERT INTO game_state VALUES ('g2', 'k', '{}')")
    row = seeded.execute("SELECT value FROM game_state WHERE game_id='g1'").fetchone()
    assert row[0] == '{"a": 1}'
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute("INSERT INTO game_state VALUES ('g1', 'k', '{}')")


def test_migration_2_upgrades_from_version_1(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:1]) == 1
    assert db.migrate(raw, db.MIGRATIONS[:2]) == 2
    tables = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "games" in tables


def test_migration_3_adds_judgements(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:2]) == 2
    assert db.migrate(raw, db.MIGRATIONS[:3]) == 3
    tables = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "judgements" in tables


def test_migration_4_adds_catalogue_columns_to_judgements(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:3]) == 3
    assert db.migrate(raw, db.MIGRATIONS[:4]) == 4
    columns = [r[1] for r in raw.execute("PRAGMA table_info(judgements)")]
    assert columns[-2:] == ["item_no", "price_gbp"]


def test_migration_5_adds_retake_to_judgements(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:4]) == 4
    assert db.migrate(raw, db.MIGRATIONS[:5]) == 5
    columns = {r[1]: r for r in raw.execute("PRAGMA table_info(judgements)")}
    assert (columns["retake"][2], columns["retake"][3], columns["retake"][4]) == (
        "INTEGER",
        1,
        "0",
    )


def test_migration_6_adds_hints_photos_and_value(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:5]) == 5
    assert db.migrate(raw, db.MIGRATIONS[:6]) == 6
    tables = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"hints", "submission_photos"} <= tables
    columns = [r[1] for r in raw.execute("PRAGMA table_info(judgements)")]
    assert columns[-1] == "value"


def test_migration_7_adds_adjustments(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:6]) == 6
    assert db.migrate(raw, db.MIGRATIONS[:7]) == 7
    columns = [r[1] for r in raw.execute("PRAGMA table_info(adjustments)")]
    assert columns == ["id", "game_id", "team_id", "points", "reason", "created_at"]


def test_migration_8_adds_request_ids(raw: sqlite3.Connection) -> None:
    assert db.migrate(raw, db.MIGRATIONS[:7]) == 7
    assert db.migrate(raw, db.MIGRATIONS[:8]) == 8
    for table in ("players", "submissions"):
        assert "request_id" in [r[1] for r in raw.execute(f"PRAGMA table_info({table})")]


def test_one_hint_per_team_and_challenge(seeded: sqlite3.Connection) -> None:
    add_player(seeded)
    repo.insert_hint(seeded, "g1", "red", "c", "p1", datetime.fromisoformat(NOW))
    repo.insert_hint(seeded, "g1", "red", "c", "p1", datetime.fromisoformat(NOW))
    assert [h["challenge_id"] for h in repo.list_hints(seeded, "g1")] == ["c"]


def test_judgement_verdict_is_constrained(seeded: sqlite3.Connection) -> None:
    add_player(seeded)
    seeded.execute(
        "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, answer,"
        " created_at) VALUES ('s1', 'g1', 'p1', 'red', 'c', 'a', ?)",
        (NOW,),
    )
    seeded.execute(
        "INSERT INTO judgements (submission_id, verdict, reason, model, created_at)"
        " VALUES ('s1', 'unsure', 'why', 'm', ?)",
        (NOW,),
    )
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO judgements (submission_id, verdict, created_at)"
            " VALUES ('s1', 'correct', ?)",
            (NOW,),
        )
    seeded.execute("DELETE FROM judgements")
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO judgements (submission_id, verdict, created_at) VALUES ('s1', 'maybe', ?)",
            (NOW,),
        )


def test_migration_9_lets_players_be_teamless_and_keeps_everything(
    raw: sqlite3.Connection,
) -> None:
    db.migrate(raw, db.MIGRATIONS[:8])
    add_game(raw)
    add_team(raw)
    add_player(raw)
    raw.execute(
        "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, created_at)"
        " VALUES ('s1', 'g1', 'p1', 'red', 'c', ?)",
        (NOW,),
    )
    assert db.migrate(raw, db.MIGRATIONS[:9]) == 9
    assert raw.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    code = raw.execute("SELECT join_code FROM games").fetchone()[0]
    assert len(code) == 6
    assert raw.execute("SELECT team_id FROM players").fetchone()[0] == "red"
    add_player(raw, "p2", "Bob", team=None)
    with pytest.raises(sqlite3.IntegrityError):  # still referenced by the submission
        raw.execute("DELETE FROM players WHERE id = 'p1'")
    with pytest.raises(sqlite3.IntegrityError):  # resends still unique per game
        raw.execute("UPDATE players SET request_id = 'r' WHERE game_id = 'g1'")


def test_a_rebuild_that_breaks_a_foreign_key_is_rolled_back(raw: sqlite3.Connection) -> None:
    steps = [
        "CREATE TABLE a (id TEXT PRIMARY KEY);"
        " CREATE TABLE b (id TEXT PRIMARY KEY, a_id TEXT REFERENCES a(id))",
        db.Rebuild("INSERT INTO b VALUES ('b1', 'missing')"),
    ]
    with pytest.raises(sqlite3.IntegrityError, match="Migration 2"):
        db.migrate(raw, steps)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 1
    assert raw.execute("SELECT count(*) FROM b").fetchone()[0] == 0
    assert raw.execute("PRAGMA foreign_keys").fetchone()[0] == 1
