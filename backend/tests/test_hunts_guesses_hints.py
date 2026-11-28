"""Savings hunts, tag photos for item challenges, several photos per answer, races, guesses
against the catalogue, and hints."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from helpers import (
    BILLY,
    CANDLE,
    MALM,
    MEATBALLS,
    FakeClock,
    FakeJudge,
    GameCtx,
    add_team,
    bearer,
    build_catalogue,
    create_game,
    join,
)
from skorbord.app import create_app
from skorbord.catalogue import Catalogue
from skorbord.judge import TagReading, Verdict
from skorbord.judging import Judged, catalogue_verdict, saving_verdict
from skorbord.schema import (
    MAX_PHOTOS,
    Content,
    FirstCorrectChallenge,
    GameFact,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)
from skorbord.scoring import fact_number, guess_distance, guess_points, hint_costs, hunt_value
from skorbord.settings import Settings
from skorbord.views import revealed_answer

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 10

SAVING = PriceHuntChallenge(id="saving", prompt="Biggest saving", rank="highest", measure="saving")
SIT = PriceHuntChallenge(
    id="sit",
    prompt="Dearest thing you can sit on",
    rank="highest",
    photos=("Price tag", "Someone sitting on it"),
    criteria="Someone sits on the item in photo 2",
)
BEE = ItemChallenge(
    id="bee",
    prompt="Find something whose name starts with B. Photograph its tag.",
    kind="photo",
    check=ItemCheck(name_pattern="^B", in_stock=None),
    points_split=(30, 20, 10),
    hint="It holds books",
    hint_cost=20,
)
HOSTED_ITEM = ItemChallenge(
    id="hosted-item", prompt="Any tag", kind="photo", check=ItemCheck(), judge="host"
)
STOCK = GuessChallenge(
    reveal="now",
    id="stock",
    prompt="How many BILLYs?",
    answer=ItemFact(item_no=BILLY, field="quantity"),
)
PACKS = GuessChallenge(
    reveal="now",
    id="packs",
    prompt="How many packages is a MALM bed?",
    answer=ItemFact(item_no=MALM, field="packages"),
    places=(20,),
)
FOOD = GuessChallenge(
    reveal="now",
    id="food",
    prompt="How many meatballs?",
    answer=ItemFact(item_no=MEATBALLS, field="quantity"),
)
PLAYERS = GuessChallenge(
    reveal="now", id="players", prompt="How many players?", answer=GameFact(game="players")
)
PAIR = FirstCorrectChallenge(id="pair", prompt="Two photos", photos=("Left", "Right"))
LATER = QuizChallenge(reveal="now", id="later", prompt="Later?", answer="x", hint="Not yet")
CONTENT = Content(
    title="Croydon",
    rounds=(
        Round(
            id="r1",
            title="Hunt",
            minutes=30,
            challenges=(SAVING, SIT, BEE, HOSTED_ITEM, STOCK, PACKS, FOOD, PLAYERS, PAIR),
        ),
        Round(id="r2", title="Later", minutes=10, challenges=(LATER,)),
    ),
)


def reading(no: str, price: float) -> TagReading:
    return TagReading(status="read", item_no=no, name="X", price_gbp=price, reason="Tag read")


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge("correct", "Looks right")


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def _client(
    settings: Settings, judge: FakeJudge, clock: FakeClock, catalogue: bool
) -> Iterator[TestClient]:
    if catalogue:
        settings.catalogue_path.parent.mkdir(parents=True)
        build_catalogue(settings.catalogue_path)
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as c:
        yield c


@pytest.fixture
def client(settings: Settings, judge: FakeJudge, clock: FakeClock) -> Iterator[TestClient]:
    yield from _client(settings, judge, clock, catalogue=True)


@pytest.fixture
def bare(settings: Settings, judge: FakeJudge, clock: FakeClock) -> Iterator[TestClient]:
    yield from _client(settings, judge, clock, catalogue=False)


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.players: dict[str, dict[str, Any]] = {}
        for name in ("Reds", "Blues", "Greens"):
            team = add_team(client, self.game, name)
            self.players[name] = join(client, team["invite_code"], name[:-1])
        self.round("next")

    def round(self, action: str) -> None:
        r = self.client.post(f"{self.game.path}/rounds/{action}", headers=self.game.admin)
        assert r.status_code == 200, r.text

    def upload(self, team: str, challenge_id: str, count: int = 1) -> Any:
        return self.client.post(
            "/api/submissions/photo",
            data={"challenge_id": challenge_id},
            files=[("photo", (f"{i}.jpg", JPEG, "image/jpeg")) for i in range(count)],
            headers=bearer(self.players[team]),
        )

    def photo(self, team: str, challenge_id: str, count: int = 1) -> Any:
        r = self.upload(team, challenge_id, count)
        assert r.status_code == 201, r.text
        return r.json()

    def text(self, team: str, challenge_id: str, answer: str) -> Any:
        r = self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(self.players[team]),
        )
        assert r.status_code == 201, r.text
        return r.json()

    def hint(self, team: str, challenge_id: str) -> Any:
        return self.client.post(
            "/api/hints", json={"challenge_id": challenge_id}, headers=bearer(self.players[team])
        )

    def hints(self, team: str) -> Any:
        return self.client.get("/api/me/hints", headers=bearer(self.players[team])).json()

    def mine(self, team: str) -> dict[str, Any]:
        r = self.client.get("/api/me/submissions", headers=bearer(self.players[team]))
        return {s["challenge_id"]: s for s in r.json()}

    def log(self, challenge_id: str) -> list[Any]:
        r = self.client.get(f"{self.game.path}/judging", headers=self.game.admin)
        return [e for e in r.json() if e["challenge_id"] == challenge_id]

    def board(self) -> Any:
        return self.client.get(f"{self.game.path}/leaderboard").json()

    def answers(self, challenge_id: str) -> dict[str, int]:
        names = {t["team_id"]: t["name"] for t in self.board()["teams"]}
        (c,) = (c for c in self.board()["challenges"] if c["challenge_id"] == challenge_id)
        return {names[a["team_id"]]: a["points"] for a in c["answers"]}

    def review(self, submission_id: str, decision: str) -> Any:
        r = self.client.post(
            f"{self.game.path}/submissions/{submission_id}/review",
            json={"decision": decision},
            headers=self.game.admin,
        )
        assert r.status_code == 200, r.text
        return r.json()


# --- savings hunts ---------------------------------------------------------------------------


def test_savings_hunt_ranks_by_the_catalogue_saving(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [reading(CANDLE, 0.5), reading(BILLY, 55)]
    w.photo("Reds", "saving")
    w.photo("Blues", "saving")
    reds, blues = w.log("saving")[1], w.log("saving")[0]
    assert (reds["result"], reds["value"], reds["price_gbp"]) == ("correct", 0.5, 0.5)
    assert reds["reason"].endswith("saves £0.50")
    # BILLY has no lower price in the catalogue: maybe an in-store reduction, so the host looks.
    assert blues["result"] == "review"
    assert blues["reason"] == "BILLY: no lower price in the catalogue; check the tag"
    assert w.answers("saving") == {"Reds": 50, "Blues": 0}
    w.review(blues["submission_id"], "approved")  # no saving known: the smallest score
    assert w.answers("saving") == {"Reds": 50, "Blues": 1}


# --- several photos ---------------------------------------------------------------------------


def test_a_tag_and_a_second_photo_are_both_checked(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    assert w.upload("Reds", "sit").status_code == 422  # it takes two
    assert w.upload("Reds", "sit", MAX_PHOTOS + 1).status_code == 413
    judge.tags = [reading(BILLY, 55)]
    judge.photo_verdicts = [Verdict(verdict="incorrect", reason="Nobody is sitting")]
    first = w.photo("Reds", "sit", 2)
    assert len(first["photo_urls"]) == 2
    assert first["photo_urls"][0] == first["photo_url"]
    tag_call, photo_call = judge.calls
    assert "candidates" in tag_call  # the tag (photo 1) is read first
    assert photo_call["labels"] == ["Price tag", "Someone sitting on it"]
    assert photo_call["criteria"] == "Someone sits on the item in photo 2"
    (entry,) = w.log("sit")
    assert (entry["result"], len(entry["photo_urls"])) == ("incorrect", 2)
    assert entry["reason"].endswith("Photos: Nobody is sitting")
    # A better photo can be sent; a model that's unsure sends it to the host.
    judge.tags = [reading(BILLY, 55)]
    judge.photo_verdicts = [Verdict(verdict="unsure", reason="Hard to tell")]
    w.photo("Reds", "sit", 2)
    assert w.mine("Reds")["sit"]["result"] == "review"
    judge.tags = [reading(BILLY, 55)]
    w.photo("Blues", "sit", 2)
    assert w.answers("sit") == {"Reds": 0, "Blues": 50}
    reviewed = w.review(w.log("sit")[1]["submission_id"], "approved")
    assert len(reviewed["photo_urls"]) == 2


def test_several_photos_without_a_tag_go_to_the_model_together(
    client: TestClient, judge: FakeJudge
) -> None:
    w = World(client)
    body = w.photo("Reds", "pair", 2)
    (call,) = judge.calls
    assert call["labels"] == ["Left", "Right"]
    assert w.mine("Reds")["pair"]["result"] == "correct"
    assert body["photo_urls"] != []


def test_a_tag_that_fails_is_not_checked_further(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [TagReading(status="not_a_tag", reason="A sofa, no tag")]
    w.photo("Reds", "sit", 2)
    assert len(judge.calls) == 1
    assert w.mine("Reds")["sit"]["result"] == "incorrect"


# --- item challenges answered with a tag photo -----------------------------------------------


def test_tag_photo_item_challenge_is_a_race(
    client: TestClient, judge: FakeJudge, clock: FakeClock
) -> None:
    w = World(client)
    judge.tags = [reading(CANDLE, 0.5)]
    w.photo("Greens", "bee")
    greens = w.mine("Greens")["bee"]
    # What they found is shown, so they know why it didn't count.
    assert (greens["result"], greens["found"]) == (
        "incorrect",
        "HÖKGÖK Scented candle in glass · £0.50",
    )
    judge.tags = [reading(BILLY, 55)]
    w.photo("Blues", "bee")
    clock.advance(seconds=20)
    judge.tags = [reading(BILLY, 55)]
    w.photo("Reds", "bee")
    assert w.answers("bee") == {"Greens": 0, "Blues": 30, "Reds": 20}
    assert w.mine("Blues")["bee"]["found"] == "BILLY Bookcase · £55.00"
    # Greens' wrong item can be replaced; being right later still scores: third place.
    clock.advance(seconds=20)
    judge.tags = [reading(BILLY, 55)]
    w.photo("Greens", "bee")
    assert w.answers("bee") == {"Greens": 10, "Blues": 30, "Reds": 20}


def test_host_judged_item_photo_skips_the_model(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    assert w.photo("Reds", "hosted-item")["result"] == "review"
    assert judge.calls == []
    assert w.upload("Reds", "stock").status_code == 409  # a guess takes no photo


# --- guesses against the catalogue -----------------------------------------------------------


def test_catalogue_guess_closest_wins_and_never_reveals_the_answer(client: TestClient) -> None:
    w = World(client)
    w.text("Reds", "stock", "120")
    w.text("Blues", "stock", "about 200")
    w.text("Greens", "stock", "122")  # BILLY: 122 in stock
    assert w.answers("stock") == {"Reds": 10, "Blues": 0, "Greens": 30}
    mine = w.mine("Greens")["stock"]
    assert (mine["result"], mine["points"], mine["found"]) == ("correct", 30, None)
    assert "122" not in client.get(f"/api/games/{w.game.id}").text
    entry = w.log("stock")[0]
    assert (entry["value"], entry["decided_by"], entry["item"]["name"]) == (
        122,
        "catalogue",
        "BILLY",
    )
    w.text("Reds", "packs", "2")  # a MALM bed is two packages here
    w.text("Blues", "packs", "3")
    assert w.answers("packs") == {"Reds": 20, "Blues": 0}


def test_catalogue_guess_without_its_number_goes_to_the_host(client: TestClient) -> None:
    w = World(client)
    w.text("Reds", "food", "50")
    (entry,) = w.log("food")
    assert (entry["result"], entry["reason"]) == (
        "review",
        "The catalogue has no quantity for HUVUDROLL",
    )
    w.review(entry["submission_id"], "approved")
    assert w.answers("food") == {"Reds": 10}  # approved without a number: the last place


def test_catalogue_guess_without_a_catalogue_goes_to_the_host(bare: TestClient) -> None:
    w = World(bare)
    w.text("Reds", "stock", "1")
    assert w.mine("Reds")["stock"]["result"] == "review"


def test_player_count_guess_is_measured_against_the_players_now(client: TestClient) -> None:
    w = World(client)  # three players
    w.text("Reds", "players", "3")
    w.text("Blues", "players", "12")
    assert w.answers("players") == {"Reds": 30, "Blues": 10}
    (entry,) = (e for e in w.log("players") if e["team_id"] == w.players["Reds"]["team_id"])
    assert (entry["value"], entry["decided_by"]) == (3, "auto")
    blues = next(t for t in w.board()["teams"] if t["name"] == "Blues")
    for i in range(9):  # nine more join: Blues' 12 is now right
        join(client, add_team(client, w.game, f"Late {i}")["invite_code"], f"Late {i}")
    assert w.answers("players") == {"Reds": 10, "Blues": 30}
    assert blues["points"] == 10
    w.round("end")
    recap = client.get(f"/api/games/{w.game.id}/recap").json()
    (c,) = (c for r in recap["rounds"] for c in r["challenges"] if c["challenge_id"] == "players")
    assert c["answer"] == "12"
    assert [(e["value"], e["off_by"]) for e in c["entries"]] == [(12, 0), (3, 9)]
    assert revealed_answer(PLAYERS, [], None) == (None, None)  # no facts: nothing to reveal


def test_guess_verdict_edge_cases() -> None:
    fixed = GuessChallenge(reveal="now", id="g", prompt="?", answer=3)
    assert catalogue_verdict(fixed, {"answer": "3"}, None) is None
    row = {"answer": "about 5"}
    assert guess_distance(fixed, row, None, {}) == 2
    assert guess_distance(STOCK, row, None, {}) is None
    assert guess_points(fixed, [None, 1, 0, 1]) == [10, 10, 30, 10]  # ties share second place
    assert guess_points(fixed, [3, 1, 0]) == [0, 10, 30]
    assert guess_points(PACKS, [2, 2, 5]) == [20, 20, 0]
    assert hunt_value(SAVING, None) is None
    gone = {"team_id": "t", "challenge_id": "removed"}
    assert hint_costs(CONTENT, [gone, {"team_id": "t", "challenge_id": "bee"}]) == {"t": 20}


# --- hints ---------------------------------------------------------------------------------


def test_hints_cost_points_once_and_stay_private(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    public = client.get(f"/api/games/{w.game.id}").text
    assert "It holds books" not in public
    bee = next(
        c
        for r in client.get(f"/api/games/{w.game.id}").json()["rounds"]
        for c in r["challenges"]
        if c["id"] == "bee"
    )
    assert (bee["hint_cost"], bee["points_split"]) == (20, [30, 20, 10])
    assert w.hints("Reds") == []
    assert w.hint("Reds", "stock").status_code == 404  # no hint
    assert w.hint("Reds", "nope").status_code == 404
    assert w.hint("Reds", "later").status_code == 409  # its round hasn't started
    r = w.hint("Reds", "bee")
    assert r.status_code == 201
    taken = r.json()
    assert (taken["hint"], taken["cost"], taken["player_name"]) == ("It holds books", 20, "Red")
    assert w.hint("Reds", "bee").json() == taken  # asking again costs nothing more
    assert w.hints("Reds") == [taken]
    assert w.hints("Blues") == []
    assert "It holds books" not in client.get(f"/api/games/{w.game.id}/leaderboard").text
    reds = next(t for t in w.board()["teams"] if t["name"] == "Reds")
    assert (reds["points"], reds["hint_points"], reds["rank"]) == (-20, 20, 3)
    judge.tags = [reading(BILLY, 55)]
    w.photo("Reds", "bee")
    reds = next(t for t in w.board()["teams"] if t["name"] == "Reds")
    assert (reds["points"], reds["rank"]) == (10, 1)


# --- content validation ----------------------------------------------------------------------


def test_guess_places_must_not_increase_or_be_negative() -> None:
    with pytest.raises(ValidationError, match="must not increase"):
        GuessChallenge(reveal="now", id="g", prompt="?", answer=1, places=(1, 3))
    with pytest.raises(ValidationError, match="must not be negative"):
        GuessChallenge(reveal="now", id="g", prompt="?", answer=1, places=(1, -1))


def test_only_photo_challenges_take_photos() -> None:
    quiz = QuizChallenge(reveal="now", id="q", prompt="?", answer="x", photos=("A", "B"))
    with pytest.raises(ValidationError, match="only photo challenges take photos"):
        Content(title="T", rounds=(Round(id="r", title="R", minutes=5, challenges=(quiz,)),))
    with pytest.raises(ValidationError):
        FirstCorrectChallenge(id="p", prompt="?", photos=("A",) * (MAX_PHOTOS + 1))
    assert PAIR.photo_count == 2
    assert FirstCorrectChallenge(id="p", prompt="?").photo_count == 1


def test_catalogue_edge_cases(tmp_path: Path) -> None:
    cat = Catalogue(build_catalogue(tmp_path / "ikea.db"))
    unknown = GuessChallenge(
        reveal="now", id="u", prompt="?", answer=ItemFact(item_no="99999999", field="quantity")
    )
    judged = catalogue_verdict(unknown, {"answer": "1"}, cat)
    assert judged is not None
    assert judged.reason == "Item 99999999 isn't in the catalogue"
    billy = cat.item(BILLY)
    assert billy is not None
    assert fact_number(ItemFact(item_no=BILLY, field="name"), billy) is None
    wrong = Judged("incorrect", "Wrong item", "m")
    assert saving_verdict(wrong, billy) is wrong
    cat.close()
