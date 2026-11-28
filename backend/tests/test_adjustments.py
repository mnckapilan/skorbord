"""Host point adjustments: give or take points with a reason; totals stay derived."""

import httpx
from fastapi.testclient import TestClient

from helpers import GameCtx, add_team, create_game, join


def _adjust(
    client: TestClient, game: GameCtx, team_id: str, points: int, reason: str = "Oops"
) -> httpx.Response:
    r: httpx.Response = client.post(
        f"{game.path}/adjustments",
        json={"team_id": team_id, "points": points, "reason": reason},
        headers=game.admin,
    )
    return r


def _board(client: TestClient, game: GameCtx) -> dict[str, tuple[int, int, int]]:
    teams = client.get(f"{game.path}/leaderboard").json()["teams"]
    return {t["name"]: (t["points"], t["adjust_points"], t["rank"]) for t in teams}


def test_adjustments_count_on_the_board_and_show_in_the_results(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    blues = add_team(client, game, "Blues")
    r = _adjust(client, game, reds["id"], 3, "  Best selfie  ")
    assert r.status_code == 201, r.text
    given = r.json()
    assert (given["team_id"], given["points"], given["reason"]) == (reds["id"], 3, "Best selfie")
    assert _adjust(client, game, blues["id"], -2, "Misread tag").status_code == 201
    assert _adjust(client, game, reds["id"], -1).status_code == 201

    assert _board(client, game) == {"Reds": (2, 2, 1), "Blues": (-2, -2, 2)}
    listed = client.get(f"{game.path}/adjustments", headers=game.admin).json()
    assert [(a["points"], a["reason"]) for a in listed] == [
        (3, "Best selfie"),
        (-2, "Misread tag"),
        (-1, "Oops"),
    ]
    assert client.get(f"{game.path}/recap").json()["adjustments"] == listed

    r = client.delete(f"{game.path}/adjustments/{given['id']}", headers=game.admin)
    assert r.status_code == 204
    assert _board(client, game)["Reds"] == (-1, -1, 1)
    r = client.delete(f"{game.path}/adjustments/{given['id']}", headers=game.admin)
    assert r.status_code == 404


def test_adjustments_need_the_admin_token_a_team_and_points(client: TestClient) -> None:
    game = create_game(client)
    other = create_game(client)
    reds = add_team(client, game, "Reds")
    body = {"team_id": reds["id"], "points": 1, "reason": "x"}
    assert client.post(f"{game.path}/adjustments", json=body).status_code in (401, 403)
    assert client.get(f"{game.path}/adjustments").status_code in (401, 403)
    # Another game's team, zero points, too many, no reason.
    assert _adjust(client, other, reds["id"], 1).status_code == 404
    assert _adjust(client, game, reds["id"], 0).status_code == 422
    assert _adjust(client, game, reds["id"], 501).status_code == 422
    assert _adjust(client, game, reds["id"], 1, "   ").status_code == 422
    # One game's admin can't delete another game's adjustment.
    given = _adjust(client, game, reds["id"], 1).json()
    r = client.delete(f"{other.path}/adjustments/{given['id']}", headers=other.admin)
    assert r.status_code == 404


def test_deleting_a_team_deletes_its_adjustments(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    _adjust(client, game, reds["id"], 2)
    r = client.delete(f"{game.path}/teams/{reds['id']}", headers=game.admin)
    assert r.status_code == 204
    assert client.get(f"{game.path}/adjustments", headers=game.admin).json() == []


def test_a_team_with_players_keeps_its_adjustments(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    join(client, reds["invite_code"], "Ann")
    _adjust(client, game, reds["id"], 2)
    assert client.delete(f"{game.path}/teams/{reds['id']}", headers=game.admin).status_code == 409
    assert len(client.get(f"{game.path}/adjustments", headers=game.admin).json()) == 1
