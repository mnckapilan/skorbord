"""Changing answers (`locks`) and when teams see their results (`reveal`)."""

import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from helpers import FakeClock, FakeJudge, GameCtx, add_team, bearer, create_game, join
from skorbord import repo, views
from skorbord.app import create_app
from skorbord.clock import derive_clock
from skorbord.schema import (
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)
from skorbord.scoring import can_change
from skorbord.settings import Settings

QUIZ = QuizChallenge(id="q", prompt="Which colour?", answer="blue")
GUESS = GuessChallenge(id="g", prompt="How many?", answer=10)
ONCE = QuizChallenge(id="once", prompt="One try", answer="x", locks="on_submit", reveal="now")
CONTENT = Content(
    title="Modes",
    rounds=(
        Round(id="r1", title="One", minutes=10, challenges=(QUIZ, GUESS, ONCE)),
        Round(
            id="r2",
            title="Two",
            minutes=10,
            challenges=(QuizChallenge(id="q2", prompt="?", answer="y"),),
        ),
    ),
)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings, content=CONTENT, clock=FakeClock(), judge=FakeJudge())
    with TestClient(app) as c:
        yield c


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.red = add_team(client, self.game, "Reds")
        self.blue = add_team(client, self.game, "Blues")
        self.ann = join(client, self.red["invite_code"], "Ann")
        self.cat = join(client, self.blue["invite_code"], "Cat")
        self.round("next")

    def round(self, action: str) -> None:
        r = self.client.post(f"{self.game.path}/rounds/{action}", headers=self.game.admin)
        assert r.status_code == 200, r.text

    def submit(self, who: dict[str, Any], challenge_id: str, answer: str) -> Any:
        return self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(who),
        )

    def mine(self, who: dict[str, Any]) -> dict[str, Any]:
        r = self.client.get("/api/me/submissions", headers=bearer(who))
        return {s["challenge_id"]: s for s in r.json()}

    def board(self) -> Any:
        return self.client.get(f"{self.game.path}/leaderboard").json()


def test_defaults_by_type() -> None:
    assert (QUIZ.lock_mode, QUIZ.reveal_mode) == ("never", "end")
    assert (GUESS.lock_mode, GUESS.reveal_mode) == ("never", "end")
    hunt = PriceHuntChallenge(id="h", prompt="?")
    assert (hunt.lock_mode, hunt.reveal_mode) == ("never", "now")
    find = ItemChallenge(id="i", prompt="?", check=ItemCheck())
    assert (find.lock_mode, find.reveal_mode) == ("when_correct", "now")
    assert FirstCorrectChallenge(id="f", prompt="?").lock_mode == "when_correct"
    public = {c.id: c for c in CONTENT.public().rounds[0].challenges}
    assert (public["q"].locks, public["q"].reveal) == ("never", "end")
    assert (public["once"].locks, public["once"].reveal) == ("on_submit", "now")


def test_a_lock_on_correct_would_reveal_the_answer() -> None:
    with pytest.raises(ValidationError, match="would reveal the result"):
        QuizChallenge(id="q", prompt="?", answer="x", locks="when_correct")


def test_answers_revealed_at_the_end_stay_hidden_until_the_round_ends(
    client: TestClient,
) -> None:
    w = World(client)
    right = w.submit(w.ann, "q", "Blue").json()
    assert (right["result"], right["points"], right["can_change"]) == ("hidden", 0, True)
    w.submit(w.cat, "g", "11")
    board = w.board()
    assert [t["points"] for t in board["teams"]] == [0, 0]
    answers = {c["challenge_id"]: c["answers"] for c in board["challenges"]}
    assert [(a["result"], a["points"]) for a in answers["q"]] == [("hidden", 0)]
    w.round("end")
    mine = w.mine(w.ann)["q"]
    assert (mine["result"], mine["points"], mine["can_change"]) == ("correct", 10, False)
    assert {t["name"]: t["points"] for t in w.board()["teams"]} == {"Reds": 10, "Blues": 30}
    w.round("next")  # an earlier round stays revealed
    assert w.mine(w.cat)["g"]["result"] == "correct"


def test_one_try_answers_lock_at_once(client: TestClient) -> None:
    w = World(client)
    assert w.submit(w.ann, "once", "y").json()["can_change"] is False
    r = w.submit(w.ann, "once", "x")
    assert (r.status_code, r.json()["detail"]) == (409, "Your team's answer is locked.")


def test_a_question_being_checked_can_still_be_changed(client: TestClient) -> None:
    w = World(client)
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    # A teammate's answer the model hasn't judged yet (as if judging were still running).
    bob = join(client, w.red["invite_code"], "Bob")
    repo.insert_submission(
        conn, w.game.id, bob["player_id"], w.red["id"], "q", "teal", FakeClock()()
    )
    r = w.submit(w.ann, "q", "blue")  # the latest counts, so it may replace it
    assert r.status_code == 201, r.text
    mine = client.get("/api/me/submissions", headers=bearer(w.ann)).json()
    assert [s["answer"] for s in mine if s["challenge_id"] == "q"] == ["blue"]


def test_a_locking_answer_being_checked_cant_be_changed_yet(client: TestClient) -> None:
    w = World(client)
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    bob = join(client, w.red["invite_code"], "Bob")
    # One try, and the model is still judging it: whether it may change depends on the verdict.
    repo.insert_submission(
        conn, w.game.id, bob["player_id"], w.red["id"], "once", "y?", FakeClock()()
    )
    r = w.submit(w.ann, "once", "x")
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "Bob just sent an answer and it's being checked. Have a look in a moment.",
    )
    r = w.submit(bob, "once", "x")
    assert (r.status_code, r.json()["detail"]) == (
        409,
        "Your last answer is still being checked. Try again in a moment.",
    )
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("DELETE FROM players WHERE id = ?", (bob["player_id"],))  # e.g. removed
    r = w.submit(w.ann, "once", "x")
    conn.execute("PRAGMA foreign_keys = ON")
    assert r.json()["detail"].startswith("A teammate just sent an answer")


def test_one_try_photos_can_still_be_retaken_when_unreadable() -> None:
    photo = FirstCorrectChallenge(id="p", prompt="?", locks="on_submit")
    row = {"status": "pending", "photo_path": "x.jpg", "answer": None}
    retake = {"verdict": "incorrect", "retake": 1, "model": "m"}
    wrong = {"verdict": "incorrect", "retake": 0, "model": "m"}
    assert can_change(photo, row, retake) is True
    assert can_change(photo, row, wrong) is False


def test_unknown_challenges_cant_be_changed() -> None:
    clock = derive_clock(CONTENT, {}, FakeClock()())
    gone = {"challenge_id": "gone"}
    assert views.can_change(CONTENT, clock, gone, None) is False  # type: ignore[arg-type]
