"""Storage limits: per-game caps, the free-space guard, cleaning up idle games and stray
photos, and the operator's disk report."""

import asyncio
import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, FakeJudge, add_team, bearer, create_game, join, join_code
from sample_content import SAMPLE
from skorbord import photos, repo, storage
from skorbord.app import create_app
from skorbord.clock import to_iso
from skorbord.events import Broker
from skorbord.settings import Settings

PHOTO = "warmup-photo-1"  # first_correct photo, counts on upload
QUIZ = "warmup-quiz-1"
JPEG = b"\xff\xd8\xff\xe0" + b"jpeg-bytes" * 10
OPERATOR = {"X-Admin-Token": "dev-admin-key"}
MB = 1024 * 1024


@pytest.fixture
def settings(data_dir: Path, tmp_path: Path) -> Settings:
    return Settings(
        data_dir=data_dir,
        static_dir=tmp_path / "no-static",
        openrouter_api_key=None,
        max_players_per_game=3,
        max_teams_per_game=2,
        max_submissions_per_game=3,
        max_photo_bytes_per_game=3 * len(JPEG),
    )


class Usage(NamedTuple):
    total: int
    used: int
    free: int


@pytest.fixture
def free(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The free space the server sees: set `free[0]`."""
    space = [10_000 * MB]
    monkeypatch.setattr(storage, "disk_usage", lambda _: Usage(20_000 * MB, 0, space[0]))
    return space


def _conn(client: TestClient) -> sqlite3.Connection:
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    return conn


def _upload(client: TestClient, who: dict[str, Any], data: bytes = JPEG) -> Any:
    return client.post(
        "/api/submissions/photo",
        data={"challenge_id": PHOTO},
        files={"photo": ("p.jpg", data, "image/jpeg")},
        headers=bearer(who),
    )


# --- per-game caps ---------------------------------------------------------------------------


def test_a_full_game_turns_new_players_away(client: TestClient) -> None:
    game = create_game(client)
    code = join_code(client, game.id)
    for i in range(3):
        body = {"name": f"P{i}", "request_id": f"join-request-000{i}"}
        assert client.post(f"/api/join/{code}", json=body).status_code == 201
    r = client.post(f"/api/join/{code}", json={"name": "Late"})
    assert r.status_code == 409
    assert r.json()["detail"] == "This game is full: it already has 3 players."
    # A resend of a join that got in still gets its player back.
    again = {"name": "P0", "request_id": "join-request-0000"}
    assert client.post(f"/api/join/{code}", json=again).status_code == 201


def test_teams_are_capped_for_players_and_the_host(client: TestClient) -> None:
    game = create_game(client)
    add_team(client, game, "Reds")
    ann = join(client, add_team(client, game, "Blues"), "Ann")
    r = client.post(f"{game.path}/teams", json={"name": "Greens"}, headers=game.admin)
    assert r.status_code == 409
    assert "2 teams" in r.json()["detail"]
    r = client.post("/api/me/team", json={"name": "Greens"}, headers=bearer(ann))
    assert r.status_code == 409
    assert r.json()["detail"] == "This game already has 2 teams, the most it can have. Join one."


def test_answers_are_capped_per_game(client: TestClient) -> None:
    game = create_game(client)
    ann = join(client, add_team(client, game, "Reds"), "Ann")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    for answer in ("a", "b", "c"):
        body = {"challenge_id": QUIZ, "answer": answer, "request_id": f"answer-request-{answer}"}
        assert client.post("/api/submissions", json=body, headers=bearer(ann)).status_code == 201
    body = {"challenge_id": QUIZ, "answer": "d"}
    r = client.post("/api/submissions", json=body, headers=bearer(ann))
    assert r.status_code == 409
    assert "all the answers it can" in r.json()["detail"]
    assert _upload(client, ann).status_code == 409
    # Resends still return what was stored.
    body = {"challenge_id": QUIZ, "answer": "a", "request_id": "answer-request-a"}
    assert client.post("/api/submissions", json=body, headers=bearer(ann)).status_code == 201


def test_photo_bytes_are_capped_per_game(
    client: TestClient, settings: Settings, free: list[int]
) -> None:
    game = create_game(client)
    ann = join(client, add_team(client, game, "Reds"), "Ann")
    cat = join(client, add_team(client, game, "Blues"), "Cat")
    other = create_game(client)
    bob = join(client, add_team(client, other, "Blues"), "Bob")
    for g in (game, other):
        assert client.post(f"{g.path}/rounds/next", headers=g.admin).status_code == 200
    assert _upload(client, ann, JPEG * 2).status_code == 201
    r = _upload(client, cat, JPEG * 2)  # 4 photos' worth: over the game's 3
    assert r.status_code == 409
    assert r.json()["detail"] == "This game has no room for more photos. Tell the host."
    assert len(list(settings.photos_dir.iterdir())) == 1  # nothing saved
    assert _upload(client, cat).status_code == 201  # exactly at the cap is fine
    assert _upload(client, bob, JPEG * 3).status_code == 201  # other games have their own


# --- free space ------------------------------------------------------------------------------


def test_a_nearly_full_disk_refuses_new_games_and_photos(
    client: TestClient, settings: Settings, free: list[int]
) -> None:
    game = create_game(client)
    ann = join(client, add_team(client, game, "Reds"), "Ann")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    free[0] = settings.min_free_bytes + len(JPEG) - 1  # this photo would cross the line
    r = _upload(client, ann)
    assert r.status_code == 507
    assert "running out of space" in r.json()["detail"]
    assert list(settings.photos_dir.iterdir()) == []
    # Text answers still go in: they're tiny and the DB keeps its headroom.
    body = {"challenge_id": QUIZ, "answer": "a"}
    assert client.post("/api/submissions", json=body, headers=bearer(ann)).status_code == 201
    free[0] = settings.min_free_bytes - 1
    assert client.post("/api/games", json={"title": "More"}).status_code == 507
    free[0] = settings.min_free_bytes
    assert client.post("/api/games", json={"title": "More"}).status_code == 201


def test_free_space_comes_from_the_data_dir(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True)
    assert storage.free_bytes(settings) == shutil.disk_usage(settings.data_dir).free


# --- operator report -------------------------------------------------------------------------


def test_the_storage_report_needs_the_admin_key(
    client: TestClient, settings: Settings, free: list[int]
) -> None:
    game = create_game(client)
    assert client.get("/api/storage").status_code == 403
    assert client.get("/api/storage", headers=game.admin).status_code == 403
    ann = join(client, add_team(client, game, "Reds"), "Ann")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    assert _upload(client, ann).status_code == 201
    (settings.photos_dir / "subdir").mkdir()  # not a photo: not counted
    r = client.get("/api/storage", headers=OPERATOR)
    assert r.status_code == 200
    body = r.json()
    assert body["db_bytes"] > 0
    assert {k: v for k, v in body.items() if k != "db_bytes"} == {
        "total_bytes": 20_000 * MB,
        "free_bytes": 10_000 * MB,
        "min_free_bytes": 500 * MB,
        "accepting_uploads": True,
        "photo_count": 1,
        "photo_bytes": len(JPEG),
        "games": 1,
    }
    free[0] = 10 * MB
    assert client.get("/api/storage", headers=OPERATOR).json()["accepting_uploads"] is False


# --- cleanup ---------------------------------------------------------------------------------


def _played(client: TestClient, title: str) -> tuple[str, str]:
    """A game with a team, a player, a photo and an answer. Returns its id and photo name."""
    game = create_game(client, title)
    ann = join(client, add_team(client, game, "Reds"), f"Ann {title}")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    r = _upload(client, ann)
    assert r.status_code == 201, r.text
    body = {"challenge_id": QUIZ, "answer": "a"}
    assert client.post("/api/submissions", json=body, headers=bearer(ann)).status_code == 201
    return game.id, r.json()["photo_url"].removeprefix(photos.URL_PREFIX)


def test_idle_games_are_deleted_with_their_photos(
    client: TestClient, settings: Settings, clock: FakeClock
) -> None:
    old_id, old_photo = _played(client, "Old")
    busy_id = create_game(client, "Busy").id
    lobby_id = create_game(client, "Lobby").id
    conn = _conn(client)
    clock.advance(days=25)
    # A round starting is activity; adding minutes to one isn't a time at all.
    repo.set_state(conn, busy_id, "round.r1.started_at", to_iso(clock()))
    repo.set_state(conn, lobby_id, "round.r1.extra_minutes", "5")
    clock.advance(days=6)
    new_id, new_photo = _played(client, "New")
    broker: Broker = client.app.state.broker  # type: ignore[attr-defined]
    queue = broker.subscribe()

    storage.clean_up(conn, settings, broker, clock())

    assert client.get(f"/api/games/{old_id}").status_code == 404
    assert client.get(f"/api/games/{lobby_id}").status_code == 404
    assert client.get(f"/api/games/{busy_id}").status_code == 200
    assert client.get(f"/api/games/{new_id}").status_code == 200
    assert {p.name for p in settings.photos_dir.iterdir()} == {new_photo}
    assert old_photo != new_photo
    assert not queue.empty()  # phones still on a deleted game find out


def test_nothing_to_clean_up_pings_nobody(
    client: TestClient, settings: Settings, clock: FakeClock
) -> None:
    create_game(client)
    broker: Broker = client.app.state.broker  # type: ignore[attr-defined]
    queue = broker.subscribe()
    storage.clean_up(_conn(client), settings, broker, clock())
    assert queue.empty()


def test_idle_games_go_when_the_server_starts(
    settings: Settings, clock: FakeClock, judge: FakeJudge
) -> None:
    with TestClient(create_app(settings, clock=clock, judge=judge, content=SAMPLE)) as c:
        game_id, _ = _played(c, "Old")
    clock.advance(days=31)
    with TestClient(create_app(settings, clock=clock, judge=judge, content=SAMPLE)) as c:
        assert c.get(f"/api/games/{game_id}").status_code == 404
    assert list(settings.photos_dir.iterdir()) == []


def test_stray_photo_files_are_deleted_once_old(
    client: TestClient, settings: Settings, clock: FakeClock
) -> None:
    _, used = _played(client, "Game")
    old = time.time() - storage.ORPHAN_GRACE_SECONDS - 60
    stray = photos.save(settings.photos_dir, JPEG, "jpg")
    fresh = photos.save(settings.photos_dir, JPEG, "jpg")
    other = settings.photos_dir / "notes.txt"
    other.write_text("not ours")
    for name in (used, stray, other.name):
        os.utime(settings.photos_dir / name, (old, old))

    storage.clean_up(_conn(client), settings, Broker(), clock())

    assert {p.name for p in settings.photos_dir.iterdir()} == {used, fresh, other.name}


def test_a_failing_cleanup_is_logged_not_raised(
    client: TestClient,
    settings: Settings,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(*_: object) -> None:
        raise OSError("disk on fire")

    monkeypatch.setattr(storage, "delete_idle_games", broken)
    storage.clean_up_safely(_conn(client), settings, Broker(), clock())
    assert "cleanup failed" in caplog.text


async def test_cleanup_runs_periodically(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runs: list[object] = []
    done = asyncio.Event()

    def record(conn: object, s: object, broker: object, now: object) -> None:
        runs.append(now)
        if len(runs) == 2:
            done.set()

    monkeypatch.setattr(storage, "clean_up_safely", record)
    fast = settings.model_copy(update={"cleanup_interval_seconds": 0})
    clock = FakeClock()
    conn = sqlite3.connect(tmp_path / "x.db")
    task = asyncio.create_task(storage.clean_up_periodically(conn, fast, Broker(), clock))
    await asyncio.wait_for(done.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    conn.close()
    assert runs[0] == clock()
