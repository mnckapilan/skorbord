from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, add_team, bearer, create_game, join
from sample_content import SAMPLE as CONTENT
from skorbord.settings import DEFAULT_ADMIN_KEY


def test_create_game_defaults_title_to_content(client: TestClient) -> None:
    game = create_game(client)
    view = client.get(game.path).json()
    assert view["title"] == CONTENT.title
    assert len(game.id) == 8
    assert len(game.admin_token) >= 32


def test_create_game_custom_title_is_stripped(client: TestClient) -> None:
    game = create_game(client, "  Friday Night  ")
    assert client.get(game.path).json()["title"] == "Friday Night"


@pytest.mark.parametrize("title", ["", "   ", "x" * 61])
def test_create_game_rejects_bad_title(client: TestClient, title: str) -> None:
    assert client.post("/api/games", json={"title": title}).status_code == 422


def test_game_view_shape(client: TestClient) -> None:
    game = create_game(client)
    red = add_team(client, game, "Reds")
    join(client, red["invite_code"], "Ann")
    join(client, red["invite_code"], "Bob")
    add_team(client, game, "Blues")
    view = client.get(game.path).json()
    assert view["id"] == game.id
    assert [r["id"] for r in view["rounds"]] == [r.id for r in CONTENT.rounds]
    assert [t["name"] for t in view["teams"]] == ["Reds", "Blues"]
    assert [p["name"] for p in view["teams"][0]["players"]] == ["Ann", "Bob"]
    assert view["teams"][1]["players"] == []
    assert view["clock"]["phase"] == "lobby"
    assert view["clock"]["server_now"] == "2026-06-01T12:00:00Z"


def test_unknown_game_is_404(client: TestClient) -> None:
    r = client.get("/api/games/nope")
    assert r.status_code == 404
    assert r.json()["detail"]


def test_join_info(client: TestClient, clock: FakeClock) -> None:
    game = create_game(client, "Night")
    team = add_team(client, game, "Reds", color="#aabbcc")
    info = client.get(f"/api/join/{team['invite_code']}").json()
    assert info == {
        "game_id": game.id,
        "game_title": "Night",
        "team": {"id": team["id"], "name": "Reds", "color": "#aabbcc"},
        "phase": "lobby",
    }


def test_join_unknown_code_is_404(client: TestClient) -> None:
    assert client.get("/api/join/nope").status_code == 404
    assert client.post("/api/join/nope", json={"name": "Ann"}).status_code == 404


def test_join_creates_session_and_me(client: TestClient) -> None:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "  Ann  ")
    assert session["game_id"] == game.id
    assert session["team_id"] == team["id"]
    me = client.get("/api/me", headers=bearer(session)).json()
    assert me == {
        "player_id": session["player_id"],
        "name": "Ann",
        "game_id": game.id,
        "team_id": team["id"],
    }


def test_join_name_taken_case_insensitive_across_teams(client: TestClient) -> None:
    game = create_game(client)
    red, blue = add_team(client, game, "Reds"), add_team(client, game, "Blues")
    join(client, red["invite_code"], "Ann")
    r = client.post(f"/api/join/{blue['invite_code']}", json={"name": "ANN"})
    assert r.status_code == 409
    assert "taken" in r.json()["detail"]
    other = create_game(client)
    other_team = add_team(client, other, "Reds")
    join(client, other_team["invite_code"], "Ann")  # same name in another game is fine


@pytest.mark.parametrize("name", ["", "   ", "x" * 31])
def test_join_rejects_bad_name(client: TestClient, name: str) -> None:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    r = client.post(f"/api/join/{team['invite_code']}", json={"name": name})
    assert r.status_code == 422


def test_join_after_game_finished_is_409(client: TestClient, clock: FakeClock) -> None:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    for _ in CONTENT.rounds:
        assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
        client.post(f"{game.path}/rounds/end", headers=game.admin)
    assert client.get(f"/api/join/{team['invite_code']}").json()["phase"] == "finished"
    r = client.post(f"/api/join/{team['invite_code']}", json={"name": "Late"})
    assert r.status_code == 409


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer nope"},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer"},
    ],
)
def test_me_requires_valid_bearer(client: TestClient, headers: dict[str, str]) -> None:
    r = client.get("/api/me", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_kicked_player_token_stops_working(client: TestClient) -> None:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    r = client.delete(f"{game.path}/players/{session['player_id']}", headers=game.admin)
    assert r.status_code == 204
    assert client.get("/api/me", headers=bearer(session)).status_code == 401


def test_mutations_publish_to_the_broker(client: TestClient) -> None:
    broker = client.app.state.broker  # type: ignore[attr-defined]
    queue = broker.subscribe()
    game = create_game(client)
    assert queue.get_nowait() == "changed"
    team = add_team(client, game, "Reds")
    assert queue.get_nowait() == "changed"
    join(client, team["invite_code"], "Ann")
    assert queue.get_nowait() == "changed"
    client.get(game.path)  # reads never publish
    assert queue.empty()


def _strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in [str(k), *_strings(v)]]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return [str(node)]


def test_public_endpoints_never_leak_secrets(client: TestClient) -> None:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    secrets_ = [team["invite_code"], game.admin_token, session["token"], DEFAULT_ADMIN_KEY]
    public = [
        client.get(game.path),
        client.get(f"/api/join/{team['invite_code']}"),
        client.get("/api/me", headers=bearer(session)),
    ]
    for response in public:
        assert response.status_code == 200
        for secret in secrets_:
            assert secret not in response.text
        keys = set(_strings(response.json()))
        assert not keys & {"invite_code", "admin_token", "token", "answer", "accepted"}
