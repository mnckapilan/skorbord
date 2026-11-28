"""Scoring answers against the IKEA catalogue (ItemFact quiz answers and item challenges)."""

from collections.abc import Iterator
from typing import Any

import pytest

from helpers import BILLY, CANDLE, COMBO, LAMP, MALM, MEATBALLS, build_catalogue
from skorbord.catalogue import Catalogue
from skorbord.models import CatalogueItem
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
from skorbord.scoring import (
    check_item,
    decide,
    fact_matches,
    leaderboard,
    numbers,
    price_hunt_points,
)


@pytest.fixture(scope="module")
def cat(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Catalogue]:
    c = Catalogue(build_catalogue(tmp_path_factory.mktemp("cat") / "ikea.db"))
    yield c
    c.close()


def item(cat: Catalogue, no: str) -> CatalogueItem:
    found = cat.item(no)
    assert found is not None
    return found


def sub(answer: str | None, status: str = "pending") -> dict[str, Any]:
    return {"challenge_id": "c", "team_id": "t", "answer": answer, "status": status}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("£55", [55.0]),
        ("55.00 quid", [55.0]),
        ("£1,299.50 or 7", [1299.5, 7.0]),
        ("aisle 07 bin 00", [7.0, 0.0]),
        ("no numbers", []),
    ],
)
def test_numbers(text: str, expected: list[float]) -> None:
    assert numbers(text) == expected


@pytest.mark.parametrize(
    ("no", "field", "given", "expected"),
    [
        (BILLY, "price", "£55", True),
        (BILLY, "price", "55.00", True),
        (BILLY, "price", "£54.99", False),
        (BILLY, "price", "fifty five", False),
        (CANDLE, "price", "0.50", True),
        (COMBO, "price", "10", None),  # no price in the catalogue
        (BILLY, "quantity", "122", True),
        (BILLY, "quantity", "121", False),
        (MEATBALLS, "quantity", "5", None),
        (BILLY, "aisle", "Aisle 7", True),
        (BILLY, "aisle", "07", True),
        (BILLY, "aisle", "8", False),
        (BILLY, "aisle", "seven", False),
        (CANDLE, "aisle", "7", None),  # Market Hall: no aisle
        (MALM, "aisle", "51", True),  # from a package
        (MALM, "aisle_bin", "51/16", True),
        (MALM, "aisle_bin", "aisle 51, bin 16", True),
        (MALM, "aisle_bin", "51/15", False),
        (MALM, "aisle_bin", "51", False),
        (CANDLE, "aisle_bin", "1/1", None),
        (COMBO, "aisle", "10", True),  # bin "x2" isn't a number; the aisle still counts
        (COMBO, "aisle_bin", "10/2", False),
        (BILLY, "name", "billy", True),
        (CANDLE, "name", "HÖKGÖK!", True),
        (BILLY, "type", "bookcase", True),
        (BILLY, "design", "White", True),
        (BILLY, "measure", "80x28x202 cm", True),
        (BILLY, "design", "black", False),
        (MEATBALLS, "design", "x", None),
        # Hedged, or more numbers than the fact has: not a match (the model judges those).
        (BILLY, "price", "£55 or £60", False),
        (BILLY, "price", "maybe £55", False),
        (BILLY, "price", "£55?", False),
        (BILLY, "quantity", "122 in stock, for sure", True),
        (BILLY, "aisle", "aisle 7 or 8", False),
        (BILLY, "aisle", "7, 8", False),
        (MALM, "aisle_bin", "aisle 51, bin 16 or something else", False),
        (MALM, "aisle_bin", "51/16/17", False),
    ],
)
def test_fact_matches(
    cat: Catalogue, no: str, field: ItemField, given: str, expected: bool | None
) -> None:
    assert fact_matches(ItemFact(item_no=no, field=field), item(cat, no), given) is expected


@pytest.mark.parametrize(
    ("no", "check", "expected"),
    [
        (BILLY, ItemCheck(), True),  # default: in stock
        (LAMP, ItemCheck(), False),
        (LAMP, ItemCheck(in_stock=False), True),
        (LAMP, ItemCheck(in_stock=None), True),
        (MEATBALLS, ItemCheck(), False),  # no stock data: not in stock
        (MALM, ItemCheck(), False),  # one package isn't in stock
        (COMBO, ItemCheck(), True),  # no set figure, every package in stock
        (CANDLE, ItemCheck(max_price=1), True),
        (BILLY, ItemCheck(max_price=50), False),
        (BILLY, ItemCheck(min_price=50), True),
        (CANDLE, ItemCheck(min_price=1), False),
        (COMBO, ItemCheck(max_price=100), False),  # unknown price fails price checks
        (COMBO, ItemCheck(min_price=1), False),
        (BILLY, ItemCheck(self_serve=True), True),
        (CANDLE, ItemCheck(self_serve=True), False),
        (CANDLE, ItemCheck(self_serve=False), True),
        (MALM, ItemCheck(in_stock=None, self_serve=True), True),
        (MALM, ItemCheck(in_stock=None, item_type="SPR"), True),
        (BILLY, ItemCheck(item_type="SPR"), False),
        (CANDLE, ItemCheck(name_pattern="^h.k"), True),
        (BILLY, ItemCheck(name_pattern="SKOG$"), False),
        (LAMP, ItemCheck(in_stock=None, type_contains="LAMP"), True),
        (BILLY, ItemCheck(type_contains="lamp"), False),
        (LAMP, ItemCheck(in_stock=None, category="lighting"), True),
        (BILLY, ItemCheck(category="Lighting"), False),
        (MEATBALLS, ItemCheck(in_stock=None, category="Lighting"), False),
        (MEATBALLS, ItemCheck(in_stock=None, type_contains="x", name_pattern="x"), False),
    ],
)
def test_check_item(cat: Catalogue, no: str, check: ItemCheck, expected: bool) -> None:
    assert check_item(check, item(cat, no)) is expected


def judgement(verdict: str, model: str = "catalogue:2026-11-28", price: float | None = None) -> Any:
    return {"verdict": verdict, "model": model, "price_gbp": price, "item_no": None, "retake": 0}


CHEAP = ItemChallenge(id="c", prompt="Something under £1", check=ItemCheck(max_price=1))
AISLE = QuizChallenge(
    id="c", prompt="Which aisle is BILLY in?", answer=ItemFact(item_no=BILLY, field="aisle")
)


def test_decide_catalogue_verdicts() -> None:
    assert decide(CHEAP, sub(CANDLE), None) == ("checking", None)
    assert decide(CHEAP, sub(CANDLE), judgement("correct")) == ("correct", "catalogue")
    assert decide(CHEAP, sub(BILLY), judgement("incorrect")) == ("incorrect", "catalogue")
    assert decide(CHEAP, sub("x"), judgement("unsure")) == ("review", None)
    assert decide(CHEAP, sub(BILLY, "approved"), judgement("incorrect")) == ("correct", "host")
    assert decide(CHEAP, sub(CANDLE, "rejected"), judgement("correct")) == ("incorrect", "host")
    # A quiz fact the model judged (no exact text answer exists to match).
    assert decide(AISLE, sub("aisle seven"), judgement("correct", "fake")) == ("correct", "model")
    alt = AISLE.model_copy(update={"accepted": ("by the sofas",)})
    assert decide(alt, sub("By the sofas"), None) == ("correct", "exact")


HUNT = PriceHuntChallenge(id="h", prompt="Cheapest tag")


@pytest.mark.parametrize(
    ("challenge", "prices", "expected"),
    [
        (HUNT, [0.5, 1.0, 2.0, 5.0], [50, 25, 13, 5]),  # 12.5 rounds half up
        (HUNT, [0.5, 0.5, 3.0], [50, 50, 8]),  # ties share; 8.33 rounds to 8
        (HUNT, [0.25], [50]),
        (HUNT, [0.5, None], [50, 1]),  # approved without a known price
        (HUNT, [None], [1]),
        (HUNT, [0.0, 1.0], [1, 50]),  # a zero price can't rank
        (HUNT.model_copy(update={"points": 10}), [1.0, 1.5], [10, 7]),
        (HUNT.model_copy(update={"rank": "highest"}), [100.0, 50.0, 10.0], [50, 25, 5]),
        (HUNT.model_copy(update={"points": 0}), [1.0, 2.0], [0, 0]),
    ],
)
def test_price_hunt_points(
    challenge: PriceHuntChallenge, prices: list[float | None], expected: list[int]
) -> None:
    assert price_hunt_points(challenge, prices) == expected


def test_leaderboard_scores_price_hunts_relative_to_the_best() -> None:
    double = Round(id="d", title="D", minutes=5, double_points=True, challenges=(HUNT,))
    content = Content(title="T", rounds=(double,))
    teams = [{"id": t, "name": t, "color": "#ffffff"} for t in ("a", "b", "c", "d")]
    subs = [
        {**sub(None), "id": "1", "challenge_id": "h", "team_id": "a", "photo_path": "1.jpg"},
        {**sub(None), "id": "2", "challenge_id": "h", "team_id": "b", "photo_path": "2.jpg"},
        {**sub(None), "id": "3", "challenge_id": "h", "team_id": "c", "photo_path": "3.jpg"},
        {**sub(None), "id": "4", "challenge_id": "h", "team_id": "d", "photo_path": "4.jpg"},
    ]
    judgements = {
        "1": judgement("correct", "fake", 1.0),
        "2": judgement("correct", "fake", 0.5),
        "3": judgement("incorrect", "fake", 0.25),  # doesn't qualify: no points, not the best
        "4": judgement("unsure", "fake", 0.1),  # waiting for the host: doesn't count yet
    }
    board = leaderboard(content, teams, subs, judgements)
    assert [(t.team_id, t.points) for t in board.teams] == [
        ("b", 100),
        ("a", 50),
        ("c", 0),
        ("d", 0),
    ]
    assert [a.result for a in board.challenges[0].answers] == [
        "correct",
        "correct",
        "incorrect",
        "review",
    ]
