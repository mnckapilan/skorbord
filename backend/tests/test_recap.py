"""Results: answers and every team's entries, revealed once a round is over."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import (
    BILLY,
    CANDLE,
    COMBO,
    MALM,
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
from skorbord.models import CatalogueItem
from skorbord.schema import Content as GameContent
from skorbord.schema import (
    FirstCorrectChallenge,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)
from skorbord.scoring import fact_text, format_number
from skorbord.settings import Settings
from skorbord.views import revealed_answer

JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 10
SECRET = "Gothenburg"

CONTENT = GameContent(
    title="Recap",
    rounds=(
        Round(
            id="r1",
            title="First",
            minutes=30,
            challenges=(
                QuizChallenge(id="city", prompt="Which city?", answer=SECRET, hint="Sweden"),
                GuessChallenge(id="jar", prompt="Sweets in the jar?", answer=100),
                FirstCorrectChallenge(
                    id="selfie", prompt="Selfie", judge="none", photos=("Team", "Shelf")
                ),
                ItemChallenge(
                    id="b-item",
                    prompt="Something starting with B",
                    check=ItemCheck(name_pattern="^B"),
                    solution="BILLY",
                ),
                PriceHuntChallenge(id="cheap", prompt="Cheapest tag"),
                GuessChallenge(
                    id="stock", prompt="BILLYs?", answer=ItemFact(item_no=BILLY, field="quantity")
                ),
                QuizChallenge(
                    id="where",
                    prompt="Where's BILLY?",
                    answer=ItemFact(item_no=BILLY, field="aisle_bin"),
                ),
            ),
        ),
        Round(
            id="r2",
            title="Second",
            minutes=10,
            challenges=(QuizChallenge(id="later", prompt="Later?", answer="Malmo"),),
        ),
    ),
)


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge("correct", "Looks right")


@pytest.fixture
def client(settings: Settings, judge: FakeJudge, clock: FakeClock) -> Iterator[TestClient]:
    settings.catalogue_path.parent.mkdir(parents=True)
    build_catalogue(settings.catalogue_path)
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as c:
        yield c


class World:
    def __init__(self, client: TestClient, clock: FakeClock) -> None:
        self.client, self.clock = client, clock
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
        self.clock.advance(seconds=1)
        r = self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(self.players[team]),
        )
        assert r.status_code == 201, r.text

    def photo(self, team: str, challenge_id: str, count: int = 1) -> None:
        self.clock.advance(seconds=1)
        r = self.client.post(
            "/api/submissions/photo",
            data={"challenge_id": challenge_id},
            files=[("photo", (f"{i}.jpg", JPEG, "image/jpeg")) for i in range(count)],
            headers=bearer(self.players[team]),
        )
        assert r.status_code == 201, r.text

    def recap(self) -> Any:
        r = self.client.get(f"{self.game.path}/recap")
        assert r.status_code == 200, r.text
        return r.json()

    def challenge(self, challenge_id: str) -> Any:
        recap = self.recap()
        return next(
            c
            for rnd in recap["rounds"]
            for c in rnd["challenges"]
            if c["challenge_id"] == challenge_id
        )

    def entries(self, challenge_id: str) -> list[tuple[str, int]]:
        names = {v: k for k, v in self.teams.items()}
        return [(names[e["team_id"]], e["points"]) for e in self.challenge(challenge_id)["entries"]]


def test_unknown_game_is_404(client: TestClient) -> None:
    assert client.get("/api/games/nope/recap").status_code == 404


def test_nothing_is_revealed_before_or_during_a_round(client: TestClient, clock: FakeClock) -> None:
    w = World(client, clock)
    assert w.recap() == {"rounds": [], "adjustments": [], "photos": False}
    w.round("next")
    w.text("Reds", "city", "Stockholm")
    r = client.get(f"{w.game.path}/recap")
    assert r.json()["rounds"] == []
    for secret in (SECRET, "Stockholm", "Sweden", "BILLY"):
        assert secret not in r.text


def test_an_ended_round_reveals_answers_and_every_teams_entry(
    client: TestClient, clock: FakeClock
) -> None:
    w = World(client, clock)
    w.round("next")
    w.text("Reds", "city", "Stockholm")
    w.text("Reds", "city", SECRET.lower())  # changed: the latest counts, attempts says 2
    w.text("Blues", "city", SECRET)
    w.text("Greens", "jar", "90")
    w.text("Reds", "jar", "about 120")
    w.text("Blues", "jar", "100")
    hint = client.post(
        "/api/hints", json={"challenge_id": "city"}, headers=bearer(w.players["Blues"])
    )
    assert hint.status_code == 201
    w.round("end")

    recap = w.recap()
    assert [r["round_id"] for r in recap["rounds"]] == ["r1"]  # r2 hasn't started
    assert recap["photos"] is False
    city = w.challenge("city")
    assert (city["answer"], city["answer_item"], city["hint"]) == (SECRET, None, "Sweden")
    reds = next(e for e in city["entries"] if e["team_id"] == w.teams["Reds"])
    assert (reds["answer"], reds["attempts"], reds["hint"], reds["player_name"]) == (
        "gothenburg",
        2,
        False,
        "Red",
    )
    blues = next(e for e in city["entries"] if e["team_id"] == w.teams["Blues"])
    assert (blues["result"], blues["hint"]) == ("correct", True)

    jar = w.challenge("jar")
    assert jar["answer"] == "100"
    # Closest first (30), next (10), the rest nothing.
    assert w.entries("jar") == [("Blues", 30), ("Greens", 10), ("Reds", 0)]
    assert [(e["value"], e["off_by"]) for e in jar["entries"]] == [
        (100, 0),
        (90, 10),
        (120, 20),
    ]


def test_finds_hunts_and_catalogue_facts(
    client: TestClient, clock: FakeClock, judge: FakeJudge
) -> None:
    w = World(client, clock)
    w.round("next")
    w.text("Reds", "b-item", BILLY)
    w.text("Blues", "b-item", CANDLE)  # HÖKGÖK: doesn't start with B
    w.text("Reds", "stock", "100")
    w.text("Greens", "stock", "122")
    w.text("Blues", "where", "aisle 7 bin 0")
    from skorbord.judge import TagReading

    judge.tags = [
        TagReading(status="read", item_no=CANDLE, name="X", price_gbp=0.5, reason="Tag read"),
        TagReading(status="read", item_no=BILLY, name="X", price_gbp=55, reason="Tag read"),
    ]
    w.photo("Reds", "cheap")
    w.photo("Greens", "cheap")
    w.round("end")

    item = w.challenge("b-item")
    assert item["answer"] == "BILLY"
    assert [(e["found"], e["result"]) for e in item["entries"]] == [
        ("BILLY Bookcase · £55.00", "correct"),
        ("HÖKGÖK Scented candle in glass · £0.50", "incorrect"),
    ]
    stock = w.challenge("stock")
    assert (stock["answer"], stock["answer_item"]) == ("122", "BILLY Bookcase · £55.00")
    assert w.entries("stock") == [("Greens", 30), ("Reds", 10)]
    where = w.challenge("where")
    assert where["answer"] == "Aisle 7, bin 0"
    assert where["entries"][0]["found"] is None  # quiz facts: the answer says it all
    cheap = w.challenge("cheap")
    assert cheap["answer"] is None  # no solution in the content: what teams found tells it
    assert [(e["value"], e["points"], e["found"]) for e in cheap["entries"]] == [
        (0.5, 50, "HÖKGÖK Scented candle in glass · £0.50"),
        (55, 1, "BILLY Bookcase · £55.00"),
    ]
    assert cheap["entries"][0]["photo_urls"] == []  # photos wait for the end of the game


def test_photos_only_once_the_game_is_over(client: TestClient, clock: FakeClock) -> None:
    w = World(client, clock)
    w.round("next")
    w.photo("Reds", "selfie", count=2)
    w.photo("Blues", "selfie", count=2)
    w.round("end")
    assert w.challenge("selfie")["entries"][0]["photo_urls"] == []
    w.round("next")
    w.text("Reds", "later", "Malmo")
    w.round("end")

    recap = w.recap()
    assert recap["photos"] is True
    assert [r["round_id"] for r in recap["rounds"]] == ["r1", "r2"]
    selfie = w.challenge("selfie")
    assert w.entries("selfie") == [("Reds", 30), ("Blues", 20)]  # a race: by finishing order
    urls = selfie["entries"][0]["photo_urls"]
    assert len(urls) == 2
    assert all(u.startswith("/photos/") for u in urls)
    assert client.get(urls[1]).status_code == 200
    assert w.challenge("later")["answer"] == "Malmo"


def test_a_round_ended_early_is_revealed_while_the_next_waits(
    client: TestClient, clock: FakeClock
) -> None:
    w = World(client, clock)
    w.round("next")
    clock.advance(minutes=31)  # time ran out: same as ending it
    assert [r["round_id"] for r in w.recap()["rounds"]] == ["r1"]
    assert w.challenge("city")["entries"] == []


# --- revealed answers --------------------------------------------------------------------


@pytest.fixture
def catalogue(tmp_path: Any) -> Iterator[Catalogue]:
    cat = Catalogue(build_catalogue(tmp_path / "ikea.db"))
    yield cat
    cat.close()


def _item(catalogue: Catalogue, item_no: str) -> CatalogueItem:
    item = catalogue.item(item_no)
    assert item is not None
    return item


def test_fact_text_reads_each_field(catalogue: Catalogue) -> None:
    billy, malm, combo = (_item(catalogue, n) for n in (BILLY, MALM, COMBO))
    candle = _item(catalogue, CANDLE)

    def fact(no: str, field: Any) -> ItemFact:
        return ItemFact(item_no=no, field=field)

    assert fact_text(fact(BILLY, "price"), billy) == "£55.00"
    assert fact_text(fact(BILLY, "quantity"), billy) == "122"
    assert fact_text(fact(MALM, "packages"), malm) == "2"
    assert fact_text(fact(BILLY, "packages"), billy) is None
    assert fact_text(fact(BILLY, "aisle"), billy) == "Aisle 7"
    assert fact_text(fact(MALM, "aisle_bin"), malm) == "Aisle 51, bin 16"
    assert fact_text(fact(COMBO, "aisle_bin"), combo) == "Aisle 10"  # no numbered bin
    assert fact_text(fact(CANDLE, "aisle"), candle) is None  # Market Hall: no aisle
    assert fact_text(fact(CANDLE, "aisle_bin"), candle) is None
    assert fact_text(fact(BILLY, "design"), billy) == "white"
    assert format_number("price", 0.25) == "£0.25"
    assert format_number(None, 12.0) == "12"


def test_revealed_answer_without_a_catalogue_or_a_scored_target(catalogue: Catalogue) -> None:
    stock = GuessChallenge(id="s", prompt="p", answer=ItemFact(item_no=BILLY, field="quantity"))
    price = GuessChallenge(id="p", prompt="p", answer=ItemFact(item_no=BILLY, field="price"))
    where = QuizChallenge(id="w", prompt="p", answer=ItemFact(item_no=BILLY, field="aisle"))
    named = QuizChallenge(id="n", prompt="p", answer="x", solution="Shown instead")
    find = FirstCorrectChallenge(id="f", prompt="p")
    scored: Any = {"value": 120.0}

    assert revealed_answer(stock, [], None) == (None, None)
    assert revealed_answer(where, [], None) == (None, None)
    assert revealed_answer(stock, [None, scored], None) == ("120", None)  # what it scored with
    assert revealed_answer(stock, [], catalogue) == ("122", "BILLY Bookcase · £55.00")
    assert revealed_answer(price, [], catalogue)[0] == "£55.00"
    assert revealed_answer(named, [], catalogue) == ("Shown instead", None)
    assert revealed_answer(find, [], catalogue) == (None, None)
