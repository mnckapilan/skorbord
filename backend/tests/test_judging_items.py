"""Judging against the IKEA catalogue: item numbers, quiz facts and price-tag photos."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import (
    BILLY,
    CANDLE,
    CATALOGUE_META,
    COMBO,
    LAMP,
    MALM,
    MEATBALLS,
    FakeClock,
    FakeJudge,
    GameCtx,
    add_team,
    bearer,
    build_catalogue,
    catalogue_rows,
    create_game,
    join,
)
from skorbord.app import create_app
from skorbord.catalogue import Catalogue, build
from skorbord.judge import TagReading
from skorbord.judging import catalogue_model, catalogue_verdict, fact_texts, price_verdict
from skorbord.schema import (
    Content,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    ItemField,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
)
from skorbord.settings import Settings

JPEG = b"\xff\xd8\xff\xe0" + b"tag-photo" * 10

HUNT = PriceHuntChallenge(id="hunt", prompt="Photograph the cheapest tag")
LAMPS = PriceHuntChallenge(
    id="lamps", prompt="Cheapest lamp", check=ItemCheck(in_stock=None, type_contains="lamp")
)
HOSTED = PriceHuntChallenge(id="hosted", prompt="Cheapest tag, host reads it", judge="host")
FACT = QuizChallenge(
    reveal="now",
    id="fact",
    prompt="Which aisle is the white BILLY in?",
    answer=ItemFact(item_no=BILLY, field="aisle"),
    accepted=("by the sofas",),
    criteria="The aisle number matters",
)
STRICT = QuizChallenge(
    reveal="now",
    id="strict",
    prompt="What does the white BILLY cost?",
    answer=ItemFact(item_no=BILLY, field="price"),
    judge="exact",
)
TOY = ItemChallenge(id="toy", prompt="Something under £1", check=ItemCheck(max_price=1))
CONTENT = Content(
    title="Croydon",
    rounds=(
        Round(
            id="r",
            title="Hunt",
            minutes=30,
            double_points=False,
            challenges=(HUNT, LAMPS, HOSTED, FACT, STRICT, TOY),
        ),
    ),
)


def reading(no: str | None, price: float | None, name: str | None = "X") -> TagReading:
    return TagReading(status="read", item_no=no, name=name, price_gbp=price, reason="Tag read")


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge("correct", "Model says yes")


def _client(settings: Settings, judge: FakeJudge, catalogue: bool) -> Iterator[TestClient]:
    if catalogue:
        settings.catalogue_path.parent.mkdir(parents=True)
        build_catalogue(settings.catalogue_path)
    app = create_app(settings, content=CONTENT, clock=FakeClock(), judge=judge)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(settings: Settings, judge: FakeJudge) -> Iterator[TestClient]:
    yield from _client(settings, judge, catalogue=True)


@pytest.fixture
def bare(settings: Settings, judge: FakeJudge) -> Iterator[TestClient]:
    """No catalogue loaded."""
    yield from _client(settings, judge, catalogue=False)


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.players = {}
        for name in ("Reds", "Blues", "Greens"):
            team = add_team(client, self.game, name)
            self.players[name] = join(client, team, name[:-1])
        r = client.post(f"{self.game.path}/rounds/next", headers=self.game.admin)
        assert r.status_code == 200

    def photo(self, team: str, challenge_id: str) -> Any:
        r = self.client.post(
            "/api/submissions/photo",
            data={"challenge_id": challenge_id},
            files={"photo": ("tag.jpg", JPEG, "image/jpeg")},
            headers=bearer(self.players[team]),
        )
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

    def mine(self, team: str) -> dict[str, Any]:
        r = self.client.get("/api/me/submissions", headers=bearer(self.players[team]))
        return {s["challenge_id"]: s for s in r.json()}

    def log(self) -> list[Any]:
        r = self.client.get(f"{self.game.path}/judging", headers=self.game.admin)
        assert r.status_code == 200
        entries: list[Any] = r.json()
        return entries

    def points(self) -> dict[str, int]:
        board = self.client.get(f"{self.game.path}/leaderboard").json()
        return {t["name"]: t["points"] for t in board["teams"]}


# --- price hunts -----------------------------------------------------------------------------


def test_price_hunt_ranks_teams_relative_to_the_best(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [reading(CANDLE, 0.5), reading(BILLY, 55), reading(MEATBALLS, 7.95)]
    for team in ("Reds", "Blues", "Greens"):
        w.photo(team, "hunt")
    assert w.points() == {"Reds": 50, "Blues": 1, "Greens": 3}
    reds = w.mine("Reds")["hunt"]
    assert (reds["result"], reds["points"]) == ("correct", 50)
    assert reds["found"] == "HÖKGÖK Scented candle in glass · £0.50"
    # A better tag can be sent at any time: the latest counts, and ties share the top score.
    judge.tags = [reading(CANDLE, 0.5)]
    w.photo("Blues", "hunt")
    assert w.points() == {"Reds": 50, "Blues": 50, "Greens": 3}
    entry = next(e for e in w.log() if e["team_id"] and e["price_gbp"] == 7.95)
    assert entry["item"]["name"] == "HUVUDROLL"
    assert (entry["result"], entry["decided_by"], entry["verdict"]) == (
        "correct",
        "model",
        "correct",
    )
    assert judge.calls[0]["challenge"] == "Photograph the cheapest tag"
    assert judge.calls[0]["candidates"] is None


def test_tag_price_disagreeing_with_the_catalogue_goes_to_the_host(
    client: TestClient, judge: FakeJudge
) -> None:
    w = World(client)
    judge.tags = [reading(CANDLE, 0.4)]
    assert w.photo("Reds", "hunt")["result"] == "checking"
    (entry,) = w.log()
    assert entry["result"] == "review"
    assert entry["reason"] == "Tag says £0.40, catalogue £0.50 (HÖKGÖK)"
    assert entry["price_gbp"] == 0.5  # what counts if the host approves
    r = client.post(
        f"{w.game.path}/submissions/{entry['submission_id']}/review",
        json={"decision": "approved"},
        headers=w.game.admin,
    )
    assert r.json()["decided_by"] == "host"
    assert w.points()["Reds"] == 50


@pytest.mark.parametrize(
    ("tag", "result", "reason"),
    [
        (TagReading(status="not_a_tag", reason="A screen"), "incorrect", "A screen"),
        (TagReading(status="unreadable", reason="Too blurry"), "retake", "Too blurry"),
        (TagReading(status="error", reason="Judge timed out"), "review", "Judge timed out"),
        (reading("99999999", 1, name=None), "review", "Tag reads 99999999; not in the catalogue"),
        (reading(None, 1, name=None), "review", "Tag reads nothing legible; not in the catalogue"),
        (reading(COMBO, None), "review", "JONAXEL: no price in the catalogue"),
    ],
)
def test_price_hunt_outcomes(
    client: TestClient, judge: FakeJudge, tag: TagReading, result: str, reason: str
) -> None:
    w = World(client)
    judge.tags = [tag]
    w.photo("Reds", "hunt")
    (entry,) = w.log()
    assert (entry["result"], entry["reason"]) == (result, reason)
    assert w.points()["Reds"] == 0


def test_unreadable_tag_asks_the_team_to_retake_it(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [TagReading(status="unreadable", reason="Article number is blurred")]
    w.photo("Reds", "hunt")
    mine = w.mine("Reds")["hunt"]
    assert (mine["result"], mine["points"]) == ("retake", 0)
    (entry,) = w.log()
    assert (entry["result"], entry["verdict"], entry["decided_by"]) == ("retake", "incorrect", None)
    board = client.get(f"{w.game.path}/leaderboard").json()
    assert [a["result"] for a in board["challenges"][0]["answers"]] == ["retake"]
    # A sharper photo replaces it.
    judge.tags = [reading(CANDLE, 0.5)]
    w.photo("Reds", "hunt")
    assert w.mine("Reds")["hunt"]["result"] == "correct"
    assert w.points()["Reds"] == 50


def test_host_can_still_decide_a_retake(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [TagReading(status="unreadable", reason="Glare")]
    w.photo("Reds", "hunt")
    (entry,) = w.log()
    r = client.post(
        f"{w.game.path}/submissions/{entry['submission_id']}/review",
        json={"decision": "rejected"},
        headers=w.game.admin,
    )
    assert (r.json()["result"], r.json()["decided_by"]) == ("incorrect", "host")


def test_misread_number_is_resolved_with_catalogue_candidates(
    client: TestClient, judge: FakeJudge
) -> None:
    w = World(client)
    judge.tags = [reading("20608739", 0.5, name="HÖKGÖK"), reading(CANDLE, 0.5)]
    w.photo("Reds", "hunt")
    assert w.mine("Reds")["hunt"]["result"] == "correct"
    first, second = judge.calls
    assert first["candidates"] is None
    (candidate,) = second["candidates"]
    assert candidate.model_dump() == {
        "article_number": "206.087.33",
        "name": "HÖKGÖK",
        "description": "Scented candle in glass, Vanilla pale beige",
        "price_gbp": 0.5,
    }


def test_every_tag_read_counts_against_the_budget(
    settings: Settings, judge: FakeJudge, client: TestClient
) -> None:
    misread = [reading("20608739", 0.5, name="HÖKGÖK"), reading(CANDLE, 0.5)]
    judge.tags = list(misread)
    World(client).photo("Reds", "hunt")
    calls = client.app.state.db.execute("SELECT calls FROM judgements")  # type: ignore[attr-defined]
    assert [r[0] for r in calls] == [2]
    # With one call left, the second look isn't taken.
    judge.calls.clear()
    judge.tags = list(misread)
    capped = settings.model_copy(update={"judge_calls_per_game": 1})
    with TestClient(create_app(capped, content=CONTENT, clock=FakeClock(), judge=judge)) as c:
        w = World(c)
        w.photo("Reds", "hunt")
        assert len(judge.calls) == 1
        (entry,) = w.log()
        assert entry["reason"] == "Tag reads 20608739 HÖKGÖK; not in the catalogue"


def test_candidate_pick_must_be_one_of_the_candidates(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    # The model "picks" BILLY, which wasn't offered: not trusted.
    judge.tags = [reading("20608739", 0.5, name="HÖKGÖK"), reading(BILLY, 55)]
    w.photo("Reds", "hunt")
    (entry,) = w.log()
    assert entry["reason"] == "Tag reads 20608739 HÖKGÖK; not in the catalogue"
    # A name nothing in the catalogue matches: no second look.
    judge.calls.clear()
    judge.tags = [reading("20608739", 0.5, name="ZZZYX")]
    w.photo("Blues", "hunt")
    assert len(judge.calls) == 1


def test_price_hunt_check_must_hold(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    judge.tags = [reading(CANDLE, 0.5), reading(LAMP, 15)]
    w.photo("Reds", "lamps")
    w.photo("Blues", "lamps")
    results = {e["reason"]: e["result"] for e in w.log()}
    assert results == {
        "HÖKGÖK Scented candle in glass · £0.50: doesn't meet the challenge": "incorrect",
        "FADO Table lamp · £15.00": "correct",  # out of stock, but stock doesn't matter here
    }
    assert w.points() == {"Blues": 50, "Reds": 0, "Greens": 0}


def test_host_read_price_hunt_skips_the_model(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    assert w.photo("Reds", "hosted")["result"] == "review"
    assert judge.calls == []


def test_price_hunt_without_catalogue_goes_to_the_host(bare: TestClient, judge: FakeJudge) -> None:
    w = World(bare)
    judge.tags = [reading(CANDLE, 0.5)]
    w.photo("Reds", "hunt")
    (entry,) = w.log()
    assert (entry["result"], entry["reason"], entry["item"]) == (
        "review",
        "No IKEA catalogue is loaded",
        None,
    )
    assert judge.calls == []


# --- quiz facts and item numbers -------------------------------------------------------------


def test_quiz_fact_matched_by_the_catalogue_needs_no_model(
    client: TestClient, judge: FakeJudge
) -> None:
    w = World(client)
    body = w.text("Reds", "fact", "Aisle 7")
    assert body["result"] == "correct"  # decided before the response: no "checking"
    assert body["found"] is None  # quiz facts don't echo the item back
    assert judge.calls == []
    (entry,) = w.log()
    assert (entry["decided_by"], entry["reason"]) == ("catalogue", "Matches the catalogue (aisle)")
    assert entry["source"] == "catalogue"
    assert entry["item"]["item_no"] == BILLY


def test_quiz_fact_otherwise_judged_by_the_model_with_catalogue_context(
    client: TestClient, judge: FakeJudge
) -> None:
    w = World(client)
    assert w.text("Reds", "fact", "aisle seven")["result"] == "checking"
    assert w.mine("Reds")["fact"]["result"] == "correct"
    (call,) = judge.calls
    assert (call["expected"], call["accepted"]) == ("aisle 07", ("by the sofas",))
    assert call["criteria"] == (
        "The aisle number matters\n"
        "From the store's catalogue: BILLY Bookcase, white, 80x28x202 cm, £55.00, "
        "122 in stock, aisle 07/00."
    )
    (entry,) = w.log()
    assert (entry["decided_by"], entry["item"]["item_no"]) == ("model", BILLY)
    assert entry["source"] == "model"


def test_accepted_alternates_still_match_exactly(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    assert w.text("Reds", "fact", "By the sofas!")["result"] == "correct"
    (entry,) = w.log()
    assert (entry["decided_by"], entry["verdict"]) == ("exact", None)
    assert entry["source"] is None
    assert entry["item"]["item_no"] == BILLY  # the host still sees what the catalogue says
    assert judge.calls == []


def test_exact_quiz_fact_never_asks_the_model(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    assert w.text("Reds", "strict", "£55")["result"] == "correct"
    assert w.text("Blues", "strict", "fifty five")["result"] == "incorrect"
    assert judge.calls == []
    reasons = {e["reason"] for e in w.log()}
    assert "Catalogue says £55.00" in reasons


def test_item_numbers_are_checked_at_once(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    body = w.text("Reds", "toy", "206.087.33")
    assert (body["result"], body["found"]) == ("correct", "HÖKGÖK Scented candle in glass · £0.50")
    assert w.text("Blues", "toy", BILLY)["result"] == "incorrect"
    assert w.text("Greens", "toy", "123")["result"] == "review"
    assert judge.calls == []
    reasons = sorted(e["reason"] for e in w.log())
    assert reasons == [
        "'123' isn't an item in the catalogue",
        "BILLY Bookcase · £55.00: does not meet the challenge",
        "HÖKGÖK Scented candle in glass · £0.50: meets the challenge",
    ]


def test_catalogue_answers_without_a_catalogue_go_to_the_host(
    bare: TestClient, judge: FakeJudge
) -> None:
    w = World(bare)
    assert w.text("Reds", "fact", "aisle 7")["result"] == "review"
    assert w.text("Reds", "toy", CANDLE)["result"] == "review"
    assert {e["reason"] for e in w.log()} == {"No IKEA catalogue is loaded"}
    assert {e["item"] for e in w.log()} == {None}
    assert judge.calls == []


def test_verdicts_are_kept_when_the_catalogue_changes(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    w = World(client)
    w.text("Reds", "toy", CANDLE)
    # A new snapshot without the candle: the stored verdict still stands.
    rows = [r for r in catalogue_rows() if r["item_no"] != CANDLE]
    build(rows, CATALOGUE_META, tmp_path / "new.db")
    r = client.put(
        "/api/catalogue",
        content=(tmp_path / "new.db").read_bytes(),
        headers={"X-Admin-Token": settings.admin_key.get_secret_value()},
    )
    assert r.status_code == 200
    mine = w.mine("Reds")["toy"]
    assert (mine["result"], mine["found"]) == ("correct", None)  # no longer in the catalogue


# --- pure helpers ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def cat(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Catalogue]:
    c = Catalogue(build_catalogue(tmp_path_factory.mktemp("cat") / "ikea.db"))
    yield c
    c.close()


@pytest.mark.parametrize(
    ("no", "field", "expected"),
    [
        (BILLY, "price", ["£55.00"]),
        (COMBO, "price", []),
        (BILLY, "quantity", ["122"]),
        (MEATBALLS, "quantity", []),
        (BILLY, "aisle", ["aisle 07"]),
        (MALM, "aisle", ["aisle 51"]),
        (MALM, "aisle_bin", ["aisle 51, bin 16"]),
        (COMBO, "aisle_bin", []),  # bin "x2" isn't a number
        (CANDLE, "aisle", []),
        (BILLY, "name", ["BILLY"]),
        (MEATBALLS, "design", []),
    ],
)
def test_fact_texts(cat: Catalogue, no: str, field: ItemField, expected: list[str]) -> None:
    item = cat.item(no)
    assert item is not None
    assert fact_texts(ItemFact(item_no=no, field=field), item) == expected


def test_catalogue_verdict_edge_cases(cat: Catalogue) -> None:
    row = {"answer": "7"}
    missing = FACT.model_copy(update={"answer": ItemFact(item_no="99999999", field="aisle")})
    judged = catalogue_verdict(missing, row, cat)
    assert judged is not None
    assert (judged.verdict, judged.reason) == ("unsure", "Item 99999999 isn't in the catalogue")
    no_aisle = FACT.model_copy(update={"answer": ItemFact(item_no=CANDLE, field="aisle")})
    judged = catalogue_verdict(no_aisle, row, cat)
    assert judged is not None
    assert judged.reason == "The catalogue has no aisle for HÖKGÖK"
    assert catalogue_verdict(HUNT, row, cat) is None  # photos are read by the model
    plain = QuizChallenge(reveal="now", id="q", prompt="?", answer="x")
    assert catalogue_verdict(plain, row, cat) is None
    assert judged.model == "catalogue:2026-11-28"
    assert catalogue_model(None) == "catalogue"


def test_price_verdict_with_no_tag_price_trusts_the_catalogue(cat: Catalogue) -> None:
    item = cat.item(BILLY)
    assert item is not None
    judged = price_verdict(ItemCheck(in_stock=None), item, None, "m")
    assert (judged.verdict, judged.price_gbp, judged.item_no) == ("correct", 55.0, BILLY)
