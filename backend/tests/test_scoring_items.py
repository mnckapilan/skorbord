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
    QuizChallenge,
    Round,
)
from skorbord.scoring import check_item, fact_matches, is_correct, leaderboard, numbers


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


CHEAP = ItemChallenge(id="c", prompt="Something under £1", check=ItemCheck(max_price=1))
AISLE = QuizChallenge(
    id="c", prompt="Which aisle is BILLY in?", answer=ItemFact(item_no=BILLY, field="aisle")
)


def test_item_challenge(cat: Catalogue) -> None:
    assert is_correct(CHEAP, sub("206.087.33"), cat) is True
    assert is_correct(CHEAP, sub(BILLY), cat) is False
    # Unknown, malformed or no catalogue: the host decides.
    assert is_correct(CHEAP, sub("99999999"), cat) is None
    assert is_correct(CHEAP, sub("a candle"), cat) is None
    assert is_correct(CHEAP, sub(None), cat) is None
    assert is_correct(CHEAP, sub(CANDLE)) is None
    # The host's verdict wins.
    assert is_correct(CHEAP, sub(BILLY, "approved"), cat) is True
    assert is_correct(CHEAP, sub(CANDLE, "rejected"), cat) is False


def test_quiz_with_item_fact(cat: Catalogue) -> None:
    assert is_correct(AISLE, sub("aisle 7"), cat) is True
    assert is_correct(AISLE, sub("9"), cat) is False
    assert is_correct(AISLE, sub("7")) is None  # no catalogue loaded
    missing = AISLE.model_copy(update={"answer": ItemFact(item_no="99999999", field="aisle")})
    assert is_correct(missing, sub("7"), cat) is None
    no_aisle = AISLE.model_copy(update={"answer": ItemFact(item_no=CANDLE, field="aisle")})
    assert is_correct(no_aisle, sub("7"), cat) is None
    # `accepted` alternates still count, catalogue or not.
    alt = AISLE.model_copy(update={"accepted": ("by the sofas",)})
    assert is_correct(alt, sub("By the sofas"), None) is True


def test_leaderboard_uses_catalogue(cat: Catalogue) -> None:
    content = Content(title="T", rounds=(Round(id="r", title="R", minutes=5, challenges=(CHEAP,)),))
    teams = [
        {"id": "a", "name": "A", "color": "#ffffff"},
        {"id": "b", "name": "B", "color": "#000000"},
    ]
    subs = [{**sub(CANDLE), "team_id": "a"}, {**sub(BILLY), "team_id": "b"}]
    board = leaderboard(content, teams, subs, cat)
    assert [(t.team_id, t.points) for t in board.teams] == [("a", 1), ("b", 0)]
    assert [a.result for a in board.challenges[0].answers] == ["correct", "incorrect"]
    pending = leaderboard(content, teams, subs)
    assert [a.result for a in pending.challenges[0].answers] == ["pending", "pending"]
