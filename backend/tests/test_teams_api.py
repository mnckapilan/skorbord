"""Players organise their own teams: join the game with its code, then start or pick a team.
Teams are free outside rounds; during one only a player without a team may pick one. The host
can move anyone at any time."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, GameCtx, add_team, bearer, create_game, join, join_game
from sample_content import SAMPLE as CONTENT
from skorbord.api import PALETTE

QUIZ = "warmup-quiz-1"


@pytest.fixture
def game(client: TestClient) -> GameCtx:
    return create_game(client)


def start(client: TestClient, session: dict[str, Any], name: str) -> Any:
    return client.post("/api/me/team", json={"name": name}, headers=bearer(session))


def pick(client: TestClient, session: dict[str, Any], team_id: str) -> Any:
    return client.put("/api/me/team", json={"team_id": team_id}, headers=bearer(session))


def me(client: TestClient, session: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = client.get("/api/me", headers=bearer(session)).json()
    return body


def teams(client: TestClient, game: GameCtx) -> dict[str, list[str]]:
    view = client.get(game.path).json()
    return {t["name"]: [p["name"] for p in t["players"]] for t in view["teams"]}


def next_round(client: TestClient, game: GameCtx) -> None:
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200


def end_round(client: TestClient, game: GameCtx) -> None:
    assert client.post(f"{game.path}/rounds/end", headers=game.admin).status_code == 200


def test_a_player_starts_a_team_and_others_pick_it(client: TestClient, game: GameCtx) -> None:
    ann, bob = join_game(client, game.id, "Ann"), join_game(client, game.id, "Bob")
    r = start(client, ann, "  Meatballs ")
    assert r.status_code == 201
    team_id = r.json()["team_id"]
    assert r.json()["can_change_team"] is True
    assert pick(client, bob, team_id).json()["team_id"] == team_id
    assert teams(client, game) == {"Meatballs": ["Ann", "Bob"]}
    assert client.get(game.path).json()["unassigned"] == []
    team = client.get(game.path).json()["teams"][0]
    assert team["color"] == PALETTE[0]


def test_starting_a_team_again_after_a_lost_reply_is_the_same_team(
    client: TestClient, game: GameCtx
) -> None:
    ann = join_game(client, game.id, "Ann")
    first = start(client, ann, "Meatballs").json()
    again = start(client, ann, "MEATBALLS")
    assert again.status_code == 201
    assert again.json() == first
    assert list(teams(client, game)) == ["Meatballs"]


def test_team_names_are_unique_and_checked(client: TestClient, game: GameCtx) -> None:
    ann, bob = join_game(client, game.id, "Ann"), join_game(client, game.id, "Bob")
    start(client, ann, "Meatballs")
    clash = start(client, bob, "meatballs")
    assert clash.status_code == 409
    assert "name" in clash.json()["detail"]
    for name in ("", "   ", "x" * 41):
        assert start(client, bob, name).status_code == 422


def test_picking_a_team_from_another_game_is_404(client: TestClient, game: GameCtx) -> None:
    foreign = add_team(client, create_game(client), "Reds")
    ann = join_game(client, game.id, "Ann")
    assert pick(client, ann, foreign["id"]).status_code == 404
    assert pick(client, ann, "nope").status_code == 404


def test_switching_tidies_up_the_team_left_empty(client: TestClient, game: GameCtx) -> None:
    ann, bob = join_game(client, game.id, "Ann"), join_game(client, game.id, "Bob")
    start(client, ann, "Meatballs")
    start(client, bob, "Hotdogs")
    hosts = add_team(client, game, "Host's pick")
    assert start(client, ann, "Lingonberry").status_code == 201
    pick(client, bob, hosts["id"])
    # Picking the team you're in changes nothing.
    assert pick(client, bob, hosts["id"]).status_code == 200
    # Empty teams nobody played in go; the colour comes free for the next team.
    assert teams(client, game) == {"Host's pick": ["Bob"], "Lingonberry": ["Ann"]}
    cat = join_game(client, game.id, "Cat")
    start(client, cat, "Flatpack")
    colours = {t["name"]: t["color"] for t in client.get(game.path).json()["teams"]}
    assert colours["Flatpack"] == PALETTE[0]


def test_a_team_that_played_stays_when_everyone_leaves(
    client: TestClient, game: GameCtx, clock: FakeClock
) -> None:
    ann = join_game(client, game.id, "Ann")
    team_id = start(client, ann, "Meatballs").json()["team_id"]
    next_round(client, game)
    sent = client.post(
        "/api/submissions", json={"challenge_id": QUIZ, "answer": "x"}, headers=bearer(ann)
    )
    assert sent.status_code == 201
    end_round(client, game)
    start(client, ann, "Hotdogs")
    assert teams(client, game) == {"Meatballs": [], "Hotdogs": ["Ann"]}
    # Nor can the host delete it: its answers are in the results.
    gone = client.delete(f"{game.path}/teams/{team_id}", headers=game.admin)
    assert gone.status_code == 409
    # Points stay with the team that earned them.
    board = client.get(f"{game.path}/leaderboard").json()["teams"]
    assert {t["name"] for t in board} == {"Meatballs", "Hotdogs"}


def test_host_points_keep_an_empty_team(client: TestClient, game: GameCtx) -> None:
    ann = join_game(client, game.id, "Ann")
    team_id = start(client, ann, "Meatballs").json()["team_id"]
    body = {"team_id": team_id, "points": 10, "reason": "Great hat"}
    assert client.post(f"{game.path}/adjustments", json=body, headers=game.admin).is_success
    start(client, ann, "Hotdogs")
    assert "Meatballs" in teams(client, game)


def test_teams_lock_during_a_round_except_for_players_without_one(
    client: TestClient, game: GameCtx, clock: FakeClock
) -> None:
    ann, bob = join_game(client, game.id, "Ann"), join_game(client, game.id, "Bob")
    meatballs = start(client, ann, "Meatballs").json()["team_id"]
    hotdogs = add_team(client, game, "Hotdogs")["id"]
    next_round(client, game)
    assert me(client, ann)["can_change_team"] is False
    locked = pick(client, ann, hotdogs)
    assert locked.status_code == 409
    assert "break" in locked.json()["detail"]
    assert start(client, ann, "Lingonberry").status_code == 409
    # Bob turned up late: he can still get into a team.
    assert me(client, bob)["can_change_team"] is True
    assert pick(client, bob, meatballs).status_code == 200
    assert pick(client, bob, hotdogs).status_code == 409
    # In the break everyone can switch again.
    end_round(client, game)
    assert pick(client, ann, hotdogs).status_code == 200


def test_no_team_changes_once_the_game_is_over(
    client: TestClient, game: GameCtx, clock: FakeClock
) -> None:
    ann = join_game(client, game.id, "Ann")
    team = add_team(client, game, "Hotdogs")
    for _ in CONTENT.rounds:
        next_round(client, game)
        end_round(client, game)
    assert me(client, ann)["can_change_team"] is False
    assert pick(client, ann, team["id"]).json()["detail"] == "The game is over."
    assert start(client, ann, "Late").status_code == 409


def test_answers_and_hints_need_a_team(client: TestClient, game: GameCtx, clock: FakeClock) -> None:
    ann = join_game(client, game.id, "Ann")
    add_team(client, game, "Hotdogs")
    next_round(client, game)
    auth = bearer(ann)
    for r in (
        client.post("/api/submissions", json={"challenge_id": QUIZ, "answer": "x"}, headers=auth),
        client.post("/api/hints", json={"challenge_id": QUIZ}, headers=auth),
        client.post(
            "/api/submissions/photo",
            data={"challenge_id": "warmup-photo-1"},
            files={"photo": ("a.jpg", b"\xff\xd8\xff", "image/jpeg")},
            headers=auth,
        ),
    ):
        assert r.status_code == 409
        assert r.json()["detail"] == "Pick a team first."
    assert client.get("/api/me/submissions", headers=auth).json() == []
    assert client.get("/api/me/hints", headers=auth).json() == []


def test_the_host_moves_players_at_any_time(
    client: TestClient, game: GameCtx, clock: FakeClock
) -> None:
    ann, bob = join_game(client, game.id, "Ann"), join(client, add_team(client, game, "A"), "Bob")
    reds = add_team(client, game, "Reds")
    next_round(client, game)
    url = f"{game.path}/players/{ann['player_id']}/team"
    view = client.put(url, json={"team_id": reds["id"]}, headers=game.admin)
    assert view.status_code == 200
    assert [p["name"] for p in view.json()["teams"][1]["players"]] == ["Ann"]
    assert view.json()["unassigned"] == []
    bob_url = f"{game.path}/players/{bob['player_id']}/team"
    view = client.put(bob_url, json={"team_id": reds["id"]}, headers=game.admin).json()
    assert [t["name"] for t in view["teams"]] == ["Reds"]  # A was left empty and unused
    missing = f"{game.path}/players/nope/team"
    assert client.put(missing, json={"team_id": reds["id"]}, headers=game.admin).status_code == 404
    assert client.put(url, json={"team_id": "nope"}, headers=game.admin).status_code == 404


def test_team_changes_publish(client: TestClient, game: GameCtx) -> None:
    ann = join_game(client, game.id, "Ann")
    broker = client.app.state.broker  # type: ignore[attr-defined]
    queue = broker.subscribe()
    team_id = start(client, ann, "Meatballs").json()["team_id"]
    assert queue.get_nowait() == "changed"
    pick(client, ann, team_id)  # no change, no ping
    assert queue.empty()
