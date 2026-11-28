import json
from typing import Any

from fastapi.testclient import TestClient

from helpers import FakeClock, GameCtx, add_team, bearer, create_game, join
from sample_content import SAMPLE as CONTENT

QUIZ = "warmup-quiz-1"
GUESS = "warmup-guess-1"
LATE_QUIZ = "finale-quiz-1"


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.red = add_team(client, self.game, "Reds")
        self.blue = add_team(client, self.game, "Blues")
        self.ann = join(client, self.red["invite_code"], "Ann")
        self.bob = join(client, self.red["invite_code"], "Bob")
        self.cat = join(client, self.blue["invite_code"], "Cat")

    def round_action(self, action: str) -> None:
        r = self.client.post(f"{self.game.path}/rounds/{action}", headers=self.game.admin)
        assert r.status_code == 200, r.text

    def submit(self, who: dict[str, Any], challenge_id: str, answer: str) -> Any:
        return self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(who),
        )

    def board(self) -> Any:
        r = self.client.get(f"{self.game.path}/leaderboard")
        assert r.status_code == 200
        return r.json()


def started(client: TestClient) -> World:
    w = World(client)
    w.round_action("next")
    return w


def test_submit_correct_quiz(client: TestClient) -> None:
    w = started(client)
    r = w.submit(w.ann, QUIZ, "  Aisle 7. ")
    assert r.status_code == 201
    body = r.json()
    assert body["answer"] == "Aisle 7."
    assert body["result"] == "correct"
    assert body["points"] == 10
    assert body["player_name"] == "Ann"
    assert body["player_id"] == w.ann["player_id"]
    assert body["challenge_id"] == QUIZ
    assert body["created_at"] == "2026-06-01T12:00:00Z"


def test_submit_incorrect_quiz(client: TestClient) -> None:
    w = started(client)
    body = w.submit(w.ann, QUIZ, "aisle 9").json()
    assert (body["result"], body["points"]) == ("checking", 0)  # the judge runs after the reply
    (mine,) = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert (mine["result"], mine["points"]) == ("incorrect", 0)


def test_submit_publishes(client: TestClient) -> None:
    w = started(client)
    broker = client.app.state.broker  # type: ignore[attr-defined]
    queue = broker.subscribe()
    assert w.submit(w.ann, QUIZ, "7").status_code == 201
    assert not queue.empty()


def test_submit_requires_auth(client: TestClient) -> None:
    w = started(client)
    r = client.post("/api/submissions", json={"challenge_id": QUIZ, "answer": "7"})
    assert r.status_code == 401
    assert client.get("/api/me/submissions").status_code == 401
    assert w.board()["teams"]


def test_submit_validation(client: TestClient) -> None:
    w = started(client)
    assert w.submit(w.ann, QUIZ, "   ").status_code == 422
    assert w.submit(w.ann, QUIZ, "x" * 201).status_code == 422


def test_unknown_challenge_is_404(client: TestClient) -> None:
    w = started(client)
    r = w.submit(w.ann, "nope", "x")
    assert r.status_code == 404
    assert r.json()["detail"] == "Challenge not found."


def test_not_open_in_lobby(client: TestClient) -> None:
    w = World(client)
    r = w.submit(w.ann, QUIZ, "7")
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge isn't open."


def test_not_open_in_other_round(client: TestClient) -> None:
    w = started(client)
    r = w.submit(w.ann, LATE_QUIZ, "1998")
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge isn't open."


def test_not_open_after_deadline(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    clock.advance(minutes=CONTENT.rounds[0].minutes, seconds=1)
    assert w.submit(w.ann, QUIZ, "7").status_code == 409


def test_open_until_deadline(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    clock.advance(minutes=CONTENT.rounds[0].minutes - 1)
    assert w.submit(w.ann, QUIZ, "7").status_code == 201


def test_not_open_after_round_ended_early(client: TestClient) -> None:
    w = started(client)
    w.round_action("end")
    assert w.submit(w.ann, QUIZ, "7").status_code == 409


def test_number_challenges_other_than_guesses_are_not_playable(client: TestClient) -> None:
    w = started(client)
    w.round_action("end")
    w.round_action("next")  # the scavenger hunt, with the tower
    r = w.submit(w.ann, "scavenger-tower", "42")
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge type isn't playable yet."


def test_a_guess_needs_a_number(client: TestClient) -> None:
    w = started(client)
    r = w.submit(w.ann, GUESS, "lots")
    assert (r.status_code, r.json()["detail"]) == (422, "Enter a number.")
    r = w.submit(w.ann, GUESS, "about 40")
    assert r.status_code == 201
    assert (r.json()["result"], r.json()["points"]) == ("correct", 30)  # the only guess so far
    changed = w.submit(w.bob, GUESS, "42")  # a teammate changes the team's guess
    assert (changed.status_code, changed.json()["attempts"]) == (201, 2)


def test_closest_guess_wins(client: TestClient) -> None:
    w = started(client)
    w.submit(w.ann, GUESS, "30")  # answer: 42
    w.submit(w.cat, GUESS, "41.5")
    board = w.board()
    (guess,) = (c for c in board["challenges"] if c["challenge_id"] == GUESS)
    assert [(a["team_id"], a["points"]) for a in guess["answers"]] == [
        (w.red["id"], 10),
        (w.blue["id"], 30),
    ]


def test_answers_can_be_changed_and_every_attempt_is_kept(client: TestClient) -> None:
    w = started(client)
    first = w.submit(w.ann, QUIZ, "wrong").json()
    # Still being checked, and a question never locks: it can be changed straight away.
    assert (first["result"], first["can_change"], first["attempts"]) == ("checking", True, 1)
    (mine,) = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert mine["can_change"] is True
    second = w.submit(w.bob, QUIZ, "7").json()  # any teammate can change it
    assert (second["answer"], second["result"], second["attempts"]) == ("7", "correct", 2)
    (mine,) = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert mine["id"] == second["id"]  # the latest counts
    log = client.get(f"{w.game.path}/judging", headers=w.game.admin).json()
    assert [e["answer"] for e in log] == ["7", "wrong"]  # all attempts are kept
    w.round_action("end")
    (mine,) = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert mine["can_change"] is False  # time's up


def test_other_team_can_still_answer(client: TestClient) -> None:
    w = started(client)
    assert w.submit(w.ann, QUIZ, "wrong").status_code == 201
    assert w.submit(w.cat, QUIZ, "7").status_code == 201


def test_double_points_and_explicit_points_in_finale(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    w.round_action("end")
    w.round_action("next")
    w.round_action("end")
    w.round_action("next")
    body = w.submit(w.ann, LATE_QUIZ, "1998").json()
    assert (body["result"], body["points"]) == ("correct", 100)
    assert w.board()["teams"][0]["points"] == 100


def test_my_submissions_only_own_team_oldest_first(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    w.submit(w.cat, QUIZ, "blue secret answer")
    w.round_action("end")
    w.round_action("next")
    clock.advance(minutes=1)
    mine = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert mine == []
    w.round_action("end")
    w.round_action("next")
    assert w.submit(w.ann, LATE_QUIZ, "1998").status_code == 201
    mine = client.get("/api/me/submissions", headers=bearer(w.bob)).json()
    assert [m["challenge_id"] for m in mine] == [LATE_QUIZ]
    assert "blue secret answer" not in json.dumps(mine)
    theirs = client.get("/api/me/submissions", headers=bearer(w.cat)).json()
    assert [m["answer"] for m in theirs] == ["blue secret answer"]


def test_my_submissions_oldest_first(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    w.submit(w.ann, QUIZ, "first")
    clock.advance(seconds=5)
    w.round_action("end")
    w.round_action("next")
    w.round_action("end")
    w.round_action("next")
    w.submit(w.bob, LATE_QUIZ, "second")
    answers = [m["answer"] for m in client.get("/api/me/submissions", headers=bearer(w.ann)).json()]
    assert answers == ["first", "second"]


def test_leaderboard_ranks_and_scored_teams(client: TestClient) -> None:
    w = started(client)
    before = w.board()
    assert [(t["name"], t["points"], t["rank"]) for t in before["teams"]] == [
        ("Reds", 0, 1),
        ("Blues", 0, 1),
    ]
    w.submit(w.cat, QUIZ, "7")
    board = w.board()
    assert [(t["name"], t["points"], t["rank"]) for t in board["teams"]] == [
        ("Blues", 10, 1),
        ("Reds", 0, 2),
    ]
    w.submit(w.ann, QUIZ, "wrong")
    board = w.board()
    by_challenge = {c["challenge_id"]: c["answers"] for c in board["challenges"]}
    assert by_challenge[QUIZ] == [
        {"team_id": w.blue["id"], "result": "correct", "points": 10, "first": False},
        {"team_id": w.red["id"], "result": "incorrect", "points": 0, "first": False},
    ]
    assert by_challenge[GUESS] == []


def test_leaderboard_unknown_game_404(client: TestClient) -> None:
    assert client.get("/api/games/nope/leaderboard").status_code == 404


def _keys(node: object) -> set[str]:
    if isinstance(node, dict):
        return {k for k, v in node.items() for k in (k, *_keys(v))}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def test_leaderboard_is_public_and_has_no_answers(client: TestClient) -> None:
    w = started(client)
    w.submit(w.ann, QUIZ, "my private guess zzz")
    w.submit(w.cat, QUIZ, "seven")
    text = client.get(f"{w.game.path}/leaderboard").text.casefold()
    game_text = client.get(w.game.path).text.casefold()
    feed = client.get(f"{w.game.path}/feed")
    assert feed.json()["events"] != []  # the correct answer is in it, its text isn't
    secrets = ["my private guess zzz", "seven", "aisle 7", "1998"]
    for blob in (text, game_text, feed.text.casefold()):
        for secret in secrets:
            assert secret not in blob
    keys = _keys(client.get(f"{w.game.path}/leaderboard").json())
    assert "answer" not in keys  # teams that answered are listed, the answer text never is
    assert {"answer", "photo_url", "token"}.isdisjoint(_keys(feed.json()))
    assert "accepted" not in game_text
