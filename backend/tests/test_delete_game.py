"""Deleting a game: the host (or ADMIN_KEY) removes everything that happened in it."""

import asyncio
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, FakeJudge, add_team, bearer, create_game, join
from skorbord import db, repo
from skorbord.app import create_app
from skorbord.catalogue import CatalogueStore
from skorbord.events import Broker
from skorbord.guard import Budget
from skorbord.judge import Verdict
from skorbord.judging import judge_submission
from skorbord.schema import Content, FirstCorrectChallenge, QuizChallenge, Round
from skorbord.settings import Settings

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg-bytes" * 10
CONTENT = Content(
    title="Delete me",
    rounds=(
        Round(
            id="r1",
            title="One",
            minutes=10,
            challenges=(
                QuizChallenge(id="q", prompt="Q?", answer="yes", hint="It's yes", reveal="now"),
                FirstCorrectChallenge(id="pair", prompt="Two", photos=("A", "B"), judge="none"),
            ),
        ),
    ),
)
TABLES = (
    "games",
    "teams",
    "players",
    "submissions",
    "submission_photos",
    "judgements",
    "hints",
    "adjustments",
    "game_state",
)


@pytest.fixture
def client(settings: Settings, clock: FakeClock, judge: FakeJudge) -> Iterator[TestClient]:
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as c:
        yield c


def _counts(client: TestClient) -> dict[str, int]:
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


def _play(client: TestClient, title: str) -> tuple[str, dict[str, str]]:
    """A game with a team, a player, a judged answer, a two-photo answer, a hint and points."""
    game = create_game(client, title)
    team = add_team(client, game, "Reds")
    ann = join(client, team, f"Ann {title}")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    r = client.post(
        "/api/submissions", json={"challenge_id": "q", "answer": "yes"}, headers=bearer(ann)
    )
    assert r.status_code == 201, r.text
    r = client.post(
        "/api/submissions/photo",
        data={"challenge_id": "pair"},
        files=[("photo", ("a.jpg", JPEG, "image/jpeg")), ("photo", ("b.jpg", JPEG, "image/jpeg"))],
        headers=bearer(ann),
    )
    assert r.status_code == 201, r.text
    assert (
        client.post("/api/hints", json={"challenge_id": "q"}, headers=bearer(ann)).status_code
        == 201
    )
    body = {"team_id": team["id"], "points": 2, "reason": "Nice"}
    assert client.post(f"{game.path}/adjustments", json=body, headers=game.admin).status_code == 201
    return game.id, {**game.admin, "player": ann["token"]}


def test_the_host_deletes_a_game_and_everything_in_it(
    client: TestClient, settings: Settings
) -> None:
    kept_id, _ = _play(client, "Kept")
    before = _counts(client)
    board = client.get(f"/api/games/{kept_id}/leaderboard").json()
    kept_photos = set(settings.photos_dir.iterdir())
    game_id, headers = _play(client, "Gone")
    assert len(set(settings.photos_dir.iterdir()) - kept_photos) == 2
    token = headers.pop("player")

    r = client.delete(f"/api/games/{game_id}", headers=headers)
    assert r.status_code == 204, r.text

    assert _counts(client) == before  # only the deleted game's rows went
    assert set(settings.photos_dir.iterdir()) == kept_photos
    assert client.get(f"/api/games/{game_id}").status_code == 404
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.get(f"/api/games/{kept_id}/leaderboard").json() == board
    assert client.delete(f"/api/games/{game_id}", headers=headers).status_code == 404


def test_deleting_needs_the_games_admin_token_or_the_admin_key(client: TestClient) -> None:
    game = create_game(client)
    other = create_game(client)
    assert client.delete(game.path).status_code == 403
    assert client.delete(game.path, headers=other.admin).status_code == 403
    r = client.delete(game.path, headers={"X-Admin-Token": "dev-admin-key"})
    assert r.status_code == 204
    assert client.get(other.path).status_code == 200


class SlowJudge(FakeJudge):
    """Holds every text verdict until `release` is set."""

    def __init__(self) -> None:
        super().__init__("correct")
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def judge_text(self, **kwargs: object) -> Verdict:
        self.started.set()
        await self.release.wait()
        return Verdict(verdict="correct", reason="Late")


async def test_a_game_deleted_while_an_answer_is_judged_records_nothing(tmp_path: Path) -> None:
    conn = db.connect(tmp_path / "x.db")
    db.migrate(conn)
    now = FakeClock()()
    game_id, _ = repo.create_game(conn, "G", now)
    team = repo.insert_team(conn, game_id, "Reds", "#ff0000", now)
    player = repo.insert_player(conn, game_id, team["id"], "Ann", now)
    row = repo.insert_submission(conn, game_id, player["id"], team["id"], "q", "maybe", now)
    judge = SlowJudge()
    task = asyncio.create_task(
        judge_submission(
            conn,
            judge,
            Broker(),
            CONTENT,
            tmp_path,
            CatalogueStore(tmp_path / "no.db"),
            Budget(10, 10, FakeClock()),
            row["id"],
            now,
        )
    )
    await judge.started.wait()
    assert repo.delete_game(conn, game_id) == []
    judge.release.set()
    await task  # no foreign-key error for the vanished submission
    assert conn.execute("SELECT count(*) FROM judgements").fetchone()[0] == 0
    conn.close()


def test_a_failed_delete_leaves_the_game_whole(client: TestClient) -> None:
    game_id, _ = _play(client, "Whole")
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    before = _counts(client)
    conn.execute(
        "CREATE TEMP TRIGGER no_delete BEFORE DELETE ON games"
        " BEGIN SELECT RAISE(ABORT, 'nope'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        repo.delete_game(conn, game_id)
    conn.execute("DROP TRIGGER no_delete")
    assert _counts(client) == before
    assert not conn.in_transaction
