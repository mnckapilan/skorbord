import pytest
from fastapi.testclient import TestClient

from helpers import GameCtx, add_team, bearer, create_game, join
from sample_content import SAMPLE as CONTENT
from skorbord.api import PALETTE
from skorbord.settings import DEFAULT_ADMIN_KEY

ADMIN_PATHS = [
    ("GET", "/admin"),
    ("POST", "/teams"),
    ("PATCH", "/teams/x"),
    ("DELETE", "/teams/x"),
    ("POST", "/teams/x/rotate-invite"),
    ("DELETE", "/players/x"),
    ("POST", "/rounds/next"),
    ("POST", "/rounds/end"),
    ("POST", "/rounds/extend"),
]


@pytest.fixture
def game(client: TestClient) -> GameCtx:
    return create_game(client)


@pytest.mark.parametrize(("method", "suffix"), ADMIN_PATHS)
def test_admin_routes_need_a_valid_token(
    client: TestClient, game: GameCtx, method: str, suffix: str
) -> None:
    url = game.path + suffix
    assert client.request(method, url).status_code == 403
    assert client.request(method, url, headers={"X-Admin-Token": "wrong"}).status_code == 403
    other = create_game(client)
    assert client.request(method, url, headers=other.admin).status_code == 403
    missing = client.request(method, f"/api/games/nope{suffix}", headers=game.admin)
    assert missing.status_code == 404


def test_admin_key_works_for_any_game(client: TestClient, game: GameCtx) -> None:
    headers = {"X-Admin-Token": DEFAULT_ADMIN_KEY}
    assert client.get(f"{game.path}/admin", headers=headers).status_code == 200
    r = client.post(f"{game.path}/teams", json={"name": "Reds"}, headers=headers)
    assert r.status_code == 201


def test_player_token_is_not_admin(client: TestClient, game: GameCtx) -> None:
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    r = client.get(f"{game.path}/admin", headers={"X-Admin-Token": session["token"]})
    assert r.status_code == 403
    assert client.get(f"{game.path}/admin", headers=bearer(session)).status_code == 403


def test_admin_view_includes_invite_codes_and_players(client: TestClient, game: GameCtx) -> None:
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    view = client.get(f"{game.path}/admin", headers=game.admin).json()
    assert view["teams"] == [
        {
            "id": team["id"],
            "name": "Reds",
            "color": team["color"],
            "invite_code": team["invite_code"],
            "players": [{"id": session["player_id"], "name": "Ann"}],
        }
    ]


def test_default_colors_cycle_through_palette(client: TestClient, game: GameCtx) -> None:
    n = len(PALETTE)
    colors = [add_team(client, game, f"T{i}")["color"] for i in range(n + 2)]
    assert len(set(colors[:n])) == n
    assert colors[n:] == colors[:2]
    assert all(len(c) == 7 and c.startswith("#") for c in colors)


def test_create_team_validation(client: TestClient, game: GameCtx) -> None:
    add_team(client, game, "Reds", color="#112233")
    dup = client.post(f"{game.path}/teams", json={"name": "reds"}, headers=game.admin)
    assert dup.status_code == 409
    for body in ({"name": ""}, {"name": "x" * 41}, {"name": "A", "color": "red"}):
        r = client.post(f"{game.path}/teams", json=body, headers=game.admin)
        assert r.status_code == 422


def test_update_team(client: TestClient, game: GameCtx) -> None:
    red, blue = add_team(client, game, "Reds"), add_team(client, game, "Blues")
    url = f"{game.path}/teams/{red['id']}"
    renamed = client.patch(url, json={"name": "Crimson"}, headers=game.admin).json()
    assert renamed["name"] == "Crimson"
    assert renamed["color"] == red["color"]
    assert renamed["invite_code"] == red["invite_code"]
    recolored = client.patch(url, json={"color": "#000000"}, headers=game.admin).json()
    assert (recolored["name"], recolored["color"]) == ("Crimson", "#000000")
    assert client.patch(url, json={}, headers=game.admin).status_code == 200
    same = client.patch(url, json={"name": "CRIMSON"}, headers=game.admin)
    assert same.status_code == 200  # renaming to itself (case change) is fine
    clash = client.patch(url, json={"name": blue["name"]}, headers=game.admin)
    assert clash.status_code == 409


def test_team_routes_404_on_unknown_or_foreign_team(client: TestClient, game: GameCtx) -> None:
    other = create_game(client)
    foreign = add_team(client, other, "Reds")
    for team_id in ("nope", foreign["id"]):
        url = f"{game.path}/teams/{team_id}"
        assert client.patch(url, json={}, headers=game.admin).status_code == 404
        assert client.delete(url, headers=game.admin).status_code == 404
        rotate = client.post(f"{url}/rotate-invite", headers=game.admin)
        assert rotate.status_code == 404


def test_delete_team(client: TestClient, game: GameCtx) -> None:
    empty, busy = add_team(client, game, "Empty"), add_team(client, game, "Busy")
    join(client, busy["invite_code"], "Ann")
    blocked = client.delete(f"{game.path}/teams/{busy['id']}", headers=game.admin)
    assert blocked.status_code == 409
    assert client.delete(f"{game.path}/teams/{empty['id']}", headers=game.admin).status_code == 204
    teams = client.get(f"{game.path}/admin", headers=game.admin).json()["teams"]
    assert [t["name"] for t in teams] == ["Busy"]
    assert client.get(f"/api/join/{empty['invite_code']}").status_code == 404


def test_rotate_invite_kills_old_link(client: TestClient, game: GameCtx) -> None:
    team = add_team(client, game, "Reds")
    old = team["invite_code"]
    rotated = client.post(f"{game.path}/teams/{team['id']}/rotate-invite", headers=game.admin)
    new = rotated.json()["invite_code"]
    assert new != old
    assert client.get(f"/api/join/{old}").status_code == 404
    assert client.get(f"/api/join/{new}").status_code == 200


def test_kick_player(client: TestClient, game: GameCtx) -> None:
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    url = f"{game.path}/players/{session['player_id']}"
    assert client.delete(url, headers=game.admin).status_code == 204
    assert client.delete(url, headers=game.admin).status_code == 404
    assert client.get(game.path).json()["teams"][0]["players"] == []
    join(client, team["invite_code"], "Ann")  # the name is free again


def test_kick_player_with_submissions_is_409(client: TestClient, game: GameCtx) -> None:
    team = add_team(client, game, "Reds")
    session = join(client, team["invite_code"], "Ann")
    db = client.app.state.db  # type: ignore[attr-defined]
    db.execute(
        "INSERT INTO submissions (id, game_id, player_id, team_id, challenge_id, created_at)"
        " VALUES ('s1', ?, ?, ?, ?, '2026-01-01T00:00:00Z')",
        (game.id, session["player_id"], team["id"], CONTENT.challenges()[0].id),
    )
    r = client.delete(f"{game.path}/players/{session['player_id']}", headers=game.admin)
    assert r.status_code == 409
    assert "submissions" in r.json()["detail"]


def test_kick_foreign_player_is_404(client: TestClient, game: GameCtx) -> None:
    other = create_game(client)
    team = add_team(client, other, "Reds")
    session = join(client, team["invite_code"], "Ann")
    r = client.delete(f"{game.path}/players/{session['player_id']}", headers=game.admin)
    assert r.status_code == 404
