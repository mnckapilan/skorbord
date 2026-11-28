from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, GameCtx, add_team, create_game
from skorbord.app import create_app
from skorbord.clock import derive_clock, from_iso, to_iso, utcnow
from skorbord.schema import Content, Round
from skorbord.settings import Settings

CONTENT = Content(
    title="T",
    rounds=(
        Round(id="r1", title="One", minutes=10, challenges=()),
        Round(id="r2", title="Two", minutes=5, challenges=()),
    ),
)


def test_iso_roundtrip_uses_z_suffix(clock: FakeClock) -> None:
    text = to_iso(clock.now)
    assert text.endswith("Z")
    assert from_iso(text) == clock.now


def test_utcnow_is_aware_utc() -> None:
    assert utcnow().utcoffset() == timedelta(0)


def test_derive_lobby(clock: FakeClock) -> None:
    c = derive_clock(CONTENT, {}, clock.now)
    assert (c.phase, c.round_id, c.deadline, c.next_round_id) == ("lobby", None, None, "r1")
    assert c.server_now == clock.now


def test_derive_lobby_without_rounds(clock: FakeClock) -> None:
    c = derive_clock(Content(title="T", rounds=()), {}, clock.now)
    assert (c.phase, c.next_round_id) == ("lobby", None)


def test_derive_uses_last_started_round(clock: FakeClock) -> None:
    state = {
        "round.r1.started_at": to_iso(clock.now - timedelta(minutes=30)),
        "round.r2.started_at": to_iso(clock.now),
    }
    c = derive_clock(CONTENT, state, clock.now)
    assert (c.phase, c.round_id, c.next_round_id) == ("playing", "r2", None)


def test_derive_ended_at_after_deadline_is_ignored(clock: FakeClock) -> None:
    state = {
        "round.r1.started_at": to_iso(clock.now),
        "round.r1.ended_at": to_iso(clock.now + timedelta(hours=5)),
    }
    c = derive_clock(CONTENT, state, clock.now)
    assert c.deadline == clock.now + timedelta(minutes=10)


@pytest.fixture
def host(client: TestClient, clock: FakeClock) -> GameCtx:
    game = create_game(client)
    add_team(client, game, "Reds")
    return game


def post(client: TestClient, host: GameCtx, path: str, **body: int) -> dict[str, object]:
    r = client.post(f"{host.path}/rounds/{path}", json=body or None, headers=host.admin)
    assert r.status_code == 200, r.text
    data: dict[str, object] = r.json()
    return data


def phase(client: TestClient, host: GameCtx) -> str:
    phase_: str = client.get(host.path).json()["clock"]["phase"]
    return phase_


def test_lobby_to_playing_to_break_by_deadline(
    client: TestClient, clock: FakeClock, host: GameCtx
) -> None:
    assert phase(client, host) == "lobby"
    started = post(client, host, "next")
    assert started["phase"] == "playing"
    assert started["round_id"] == "warmup"
    assert started["next_round_id"] == "scavenger"
    assert started["round_started_at"] == "2026-06-01T12:00:00Z"

    clock.advance(minutes=19, seconds=59)
    assert phase(client, host) == "playing"
    clock.advance(seconds=1)
    over = client.get(host.path).json()["clock"]
    assert over["phase"] == "break"
    assert over["round_id"] == "warmup"
    assert over["next_round_id"] == "scavenger"


def test_end_round_early_then_next_then_finished(
    client: TestClient, clock: FakeClock, host: GameCtx
) -> None:
    post(client, host, "next")
    clock.advance(minutes=3)
    ended = post(client, host, "end")
    assert ended["phase"] == "break"
    assert ended["deadline"] == "2026-06-01T12:03:00Z"

    clock.advance(minutes=1)
    assert post(client, host, "next")["round_id"] == "scavenger"
    post(client, host, "end")
    assert post(client, host, "next")["round_id"] == "finale"
    final = post(client, host, "end")
    assert final["phase"] == "finished"
    assert final["next_round_id"] is None
    assert phase(client, host) == "finished"


def test_finale_deadline_finishes(client: TestClient, clock: FakeClock, host: GameCtx) -> None:
    post(client, host, "next")
    post(client, host, "end")
    post(client, host, "next")
    post(client, host, "end")
    assert post(client, host, "next")["round_id"] == "finale"
    clock.advance(minutes=24)
    assert phase(client, host) == "playing"
    clock.advance(minutes=1)
    assert phase(client, host) == "finished"


def test_extend_pushes_deadline_and_stacks(
    client: TestClient, clock: FakeClock, host: GameCtx
) -> None:
    post(client, host, "next")
    post(client, host, "extend", minutes=5)
    extended = post(client, host, "extend", minutes=5)
    assert extended["deadline"] == "2026-06-01T12:30:00Z"
    clock.advance(minutes=29)
    assert phase(client, host) == "playing"
    clock.advance(minutes=1)
    assert phase(client, host) == "break"


def test_extend_after_deadline_is_rejected(
    client: TestClient, clock: FakeClock, host: GameCtx
) -> None:
    post(client, host, "next")
    clock.advance(minutes=21)
    r = client.post(f"{host.path}/rounds/extend", json={"minutes": 5}, headers=host.admin)
    assert r.status_code == 409


@pytest.mark.parametrize("minutes", [0, 31])
def test_extend_minutes_bounds(client: TestClient, host: GameCtx, minutes: int) -> None:
    post(client, host, "next")
    r = client.post(f"{host.path}/rounds/extend", json={"minutes": minutes}, headers=host.admin)
    assert r.status_code == 422


def test_invalid_transitions_are_409(client: TestClient, host: GameCtx) -> None:
    for path, body in (("end", None), ("extend", {"minutes": 5})):
        r = client.post(f"{host.path}/rounds/{path}", json=body, headers=host.admin)
        assert r.status_code == 409
        assert r.json()["detail"]
    post(client, host, "next")
    again = client.post(f"{host.path}/rounds/next", headers=host.admin)
    assert again.status_code == 409


def test_next_requires_a_team(client: TestClient) -> None:
    game = create_game(client)
    r = client.post(f"{game.path}/rounds/next", headers=game.admin)
    assert r.status_code == 409
    assert "team" in r.json()["detail"]


def test_next_without_rounds_is_409(settings: Settings, clock: FakeClock) -> None:
    app = create_app(settings, Content(title="Empty", rounds=()), clock)
    with TestClient(app) as c:
        game = create_game(c)
        add_team(c, game, "Reds")
        r = c.post(f"{game.path}/rounds/next", headers=game.admin)
        assert r.status_code == 409
        assert "no rounds" in r.json()["detail"]


def test_clocks_are_per_game(client: TestClient, host: GameCtx) -> None:
    other = create_game(client)
    post(client, host, "next")
    assert phase(client, other) == "lobby"
    assert phase(client, host) == "playing"
