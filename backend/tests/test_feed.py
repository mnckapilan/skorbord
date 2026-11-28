"""The feed: what everyone may see happen, for notifications. Never more than the board."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import FakeClock, FakeJudge, GameCtx, add_team, bearer, create_game, join
from skorbord.app import create_app
from skorbord.schema import Content, FirstCorrectChallenge, GuessChallenge, QuizChallenge, Round
from skorbord.settings import Settings
from skorbord.views import FEED_LIMIT

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 10

CONTENT = Content(
    title="Feed",
    rounds=(
        Round(
            id="r1",
            title="One",
            minutes=30,
            challenges=(
                QuizChallenge(id="now", prompt="Colour?", answer="red", reveal="now", points=20),
                QuizChallenge(id="end", prompt="Secret?", answer="hidden-answer"),
                FirstCorrectChallenge(id="race", prompt="Find a hat", judge="none"),
                FirstCorrectChallenge(id="flat", prompt="Selfie", judge="none", points_split=(10,)),
                GuessChallenge(id="guess", prompt="How many?", answer=42, reveal="now"),
            ),
        ),
        Round(id="r2", title="Two", minutes=10, challenges=()),
    ),
)


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge("correct", "Looks right")


@pytest.fixture
def client(settings: Settings, judge: FakeJudge, clock: FakeClock) -> Iterator[TestClient]:
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as c:
        yield c


class World:
    def __init__(self, client: TestClient, clock: FakeClock) -> None:
        self.client = client
        self.clock = clock
        self.game: GameCtx = create_game(client)
        self.teams: dict[str, str] = {}
        self.players: dict[str, dict[str, Any]] = {}
        for name in ("Reds", "Blues", "Greens"):
            team = add_team(client, self.game, name)
            self.teams[name] = team["id"]
            self.players[name] = join(client, team["invite_code"], name[:-1])

    def round(self, action: str) -> None:
        r = self.client.post(f"{self.game.path}/rounds/{action}", headers=self.game.admin)
        assert r.status_code == 200, r.text

    def text(self, team: str, challenge_id: str, answer: str) -> None:
        self.clock.advance(seconds=10)
        r = self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(self.players[team]),
        )
        assert r.status_code == 201, r.text

    def photo(self, team: str, challenge_id: str) -> None:
        self.clock.advance(seconds=10)
        r = self.client.post(
            "/api/submissions/photo",
            data={"challenge_id": challenge_id},
            files=[("photo", ("a.jpg", JPEG, "image/jpeg"))],
            headers=bearer(self.players[team]),
        )
        assert r.status_code == 201, r.text

    def adjust(self, team: str, points: int, reason: str) -> dict[str, Any]:
        self.clock.advance(seconds=10)
        r = self.client.post(
            f"{self.game.path}/adjustments",
            json={"team_id": self.teams[team], "points": points, "reason": reason},
            headers=self.game.admin,
        )
        assert r.status_code == 201, r.text
        given: dict[str, Any] = r.json()
        return given

    def feed(self) -> list[dict[str, Any]]:
        r = self.client.get(f"{self.game.path}/feed")
        assert r.status_code == 200, r.text
        events: list[dict[str, Any]] = r.json()["events"]
        return events

    def summary(self) -> list[tuple[Any, ...]]:
        names = {v: k for k, v in self.teams.items()}
        return [
            (e["kind"], names[e["team_id"]], e["challenge_id"], e["points"], e["place"])
            for e in self.feed()
        ]


def test_feed_shows_scores_races_places_and_host_points_newest_first(
    client: TestClient, clock: FakeClock, judge: FakeJudge
) -> None:
    w = World(client, clock)
    assert w.feed() == []
    w.round("next")
    w.text("Reds", "now", "red")  # exact: correct at once
    judge.verdict = "incorrect"
    w.text("Blues", "now", "blue")  # wrong: never in the feed
    judge.verdict = "correct"
    w.text("Greens", "now", "a sort of red")  # judged by the model: correct
    w.photo("Blues", "race")
    w.photo("Reds", "race")
    w.photo("Greens", "flat")  # every place scores the same: just a score
    w.text("Reds", "guess", "40")
    w.text("Blues", "guess", "1000")
    w.adjust("Greens", -10, "Misread tag")
    assert w.summary() == [
        ("host", "Greens", None, -10, None),
        ("ranked", "Blues", "guess", 10, 2),
        ("ranked", "Reds", "guess", 30, 1),
        ("correct", "Greens", "flat", 10, None),
        ("race", "Reds", "race", 20, 2),
        ("race", "Blues", "race", 30, 1),
        ("correct", "Greens", "now", 20, None),
        ("correct", "Reds", "now", 20, None),
    ]
    host = w.feed()[0]
    assert (host["reason"], host["id"].startswith("host.")) == ("Misread tag", True)
    # A closer guess takes first place: a new event. Reds' entry keeps its id, now 2nd, and
    # Blues' drops out: 3rd scores nothing.
    before = {e["id"] for e in w.feed()}
    w.text("Greens", "guess", "42")
    guesses = [e for e in w.summary() if e[2] == "guess"]
    assert guesses == [("ranked", "Greens", "guess", 30, 1), ("ranked", "Reds", "guess", 10, 2)]
    assert w.feed()[0]["id"] not in before
    assert w.feed()[2]["id"] in before


def test_feed_never_shows_results_revealed_at_the_end(client: TestClient, clock: FakeClock) -> None:
    w = World(client, clock)
    w.round("next")
    w.text("Reds", "end", "hidden-answer")
    assert w.feed() == []
    w.round("end")  # over: the results reveal it, the feed still doesn't
    assert w.feed() == []
    body = client.get(f"{w.game.path}/feed").text
    assert "hidden-answer" not in body
    assert w.players["Reds"]["token"] not in body


def test_feed_keeps_the_newest_events_and_drops_undone_host_points(
    client: TestClient, clock: FakeClock
) -> None:
    w = World(client, clock)
    given = [w.adjust("Reds", 5, f"Bonus {i}") for i in range(FEED_LIMIT + 1)]
    events = w.feed()
    assert len(events) == FEED_LIMIT
    assert events[0]["reason"] == f"Bonus {FEED_LIMIT}"
    assert events[-1]["reason"] == "Bonus 1"  # the oldest falls off
    r = client.delete(f"{w.game.path}/adjustments/{given[-1]['id']}", headers=w.game.admin)
    assert r.status_code == 204
    assert w.feed()[0]["reason"] == f"Bonus {FEED_LIMIT - 1}"


def test_feed_of_an_unknown_game(client: TestClient) -> None:
    assert client.get("/api/games/nope/feed").status_code == 404
