"""Pure scoring logic. Correctness and points are derived from content + stored submissions."""

import re
from collections.abc import Sequence
from typing import Any, Protocol

from skorbord.models import (
    CatalogueItem,
    CatalogueLocation,
    ChallengeResult,
    Leaderboard,
    Result,
    TeamAnswer,
    TeamScore,
)
from skorbord.schema import (
    Challenge,
    Content,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    QuizChallenge,
    Round,
)

DEFAULT_POINTS = 1

_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


class Row(Protocol):
    """Anything indexable by column name (sqlite3.Row, dict)."""

    def __getitem__(self, key: str, /) -> Any: ...


class ItemLookup(Protocol):
    """The loaded IKEA catalogue (catalogue.Catalogue), or a stand-in in tests."""

    def item(self, item_no: str, /) -> CatalogueItem | None: ...


def normalize(text: str) -> str:
    """Casefold, turn punctuation into spaces, collapse whitespace."""
    return " ".join(_NON_WORD.sub(" ", text.casefold()).split())


def numbers(text: str) -> list[float]:
    """Numbers in an answer, ignoring thousands commas: "£1,299.50 or 7" -> [1299.5, 7.0]."""
    return [float(n) for n in _NUMBER.findall(text.replace(",", ""))]


def _all_locations(item: CatalogueItem) -> list[CatalogueLocation]:
    return [*item.locations, *(loc for p in item.packages for loc in p.locations)]


def _aisles(item: CatalogueItem) -> list[tuple[int, int | None]]:
    return [
        (int(loc.aisle), int(loc.bin) if loc.bin and loc.bin.isdigit() else None)
        for loc in _all_locations(item)
        if loc.aisle and loc.aisle.isdigit()
    ]


def fact_matches(fact: ItemFact, item: CatalogueItem, given: str) -> bool | None:
    """Whether `given` states `fact` about `item`; None if the catalogue lacks that fact."""
    got = numbers(given)
    match fact.field:
        case "price" | "quantity":
            want = item.price_gbp if fact.field == "price" else item.quantity
            if want is None:
                return None
            return bool(got) and abs(got[0] - want) < 0.005
        case "aisle":
            aisles = {a for a, _ in _aisles(item)}
            return (int(got[0]) in aisles if got else False) if aisles else None
        case "aisle_bin":
            pairs = set(_aisles(item))
            if not pairs:
                return None
            return len(got) >= 2 and (int(got[0]), int(got[1])) in pairs
        case _:
            text: str | None = getattr(item, fact.field)
            return None if text is None else normalize(given) == normalize(text)


def _in_stock(item: CatalogueItem) -> bool:
    if item.quantity is not None:
        return item.quantity > 0
    # A set without its own stock figure is in stock when every package is.
    return bool(item.packages) and all((p.quantity or 0) > 0 for p in item.packages)


def check_item(check: ItemCheck, item: CatalogueItem) -> bool:
    """Whether `item` meets every condition set in `check`."""
    price = item.price_gbp
    if check.max_price is not None and (price is None or price > check.max_price):
        return False
    if check.min_price is not None and (price is None or price < check.min_price):
        return False
    if check.in_stock is not None and _in_stock(item) != check.in_stock:
        return False
    if check.self_serve is not None and bool(_aisles(item)) != check.self_serve:
        return False
    if check.item_type is not None and item.item_type != check.item_type:
        return False
    if check.name_pattern is not None and not re.search(
        check.name_pattern, item.name or "", re.IGNORECASE
    ):
        return False
    if check.type_contains is not None and (
        check.type_contains.casefold() not in (item.type or "").casefold()
    ):
        return False
    return check.category is None or check.category.casefold() == (item.category or "").casefold()


def is_correct(
    challenge: Challenge, submission: Row, catalogue: ItemLookup | None = None
) -> bool | None:
    """True/False once decided; None when the host has to decide.

    The host's approve/reject always wins. Otherwise quiz and item challenges are auto-checked;
    answers that need the catalogue stay undecided when it isn't loaded or lacks the item.
    """
    if not isinstance(challenge, QuizChallenge | ItemChallenge):
        return None
    status = submission["status"]
    if status == "approved":
        return True
    if status == "rejected":
        return False
    given = submission["answer"] or ""
    if isinstance(challenge, ItemChallenge):
        item = catalogue.item(given) if catalogue is not None else None
        return None if item is None else check_item(challenge.check, item)
    if normalize(given) in {normalize(a) for a in challenge.accepted}:
        return True
    if isinstance(challenge.answer, str):
        return normalize(given) == normalize(challenge.answer)
    fact_item = catalogue.item(challenge.answer.item_no) if catalogue is not None else None
    return None if fact_item is None else fact_matches(challenge.answer, fact_item, given)


def result_for(correct: bool | None) -> Result:
    if correct is None:
        return "pending"
    return "correct" if correct else "incorrect"


def points_for(rnd: Round, challenge: Challenge, correct: bool | None) -> int:
    if not correct:
        return 0
    points = DEFAULT_POINTS if challenge.points is None else challenge.points
    return points * 2 if rnd.double_points else points


def round_of(content: Content, challenge_id: str) -> Round | None:
    return next(
        (r for r in content.rounds if any(c.id == challenge_id for c in r.challenges)), None
    )


def submission_points(
    content: Content, submission: Row, catalogue: ItemLookup | None = None
) -> tuple[Result, int]:
    """Result and points for one stored submission (unknown challenges score nothing)."""
    rnd = round_of(content, submission["challenge_id"])
    challenge = content.challenge(submission["challenge_id"])
    if rnd is None or challenge is None:
        return "pending", 0
    correct = is_correct(challenge, submission, catalogue)
    return result_for(correct), points_for(rnd, challenge, correct)


def leaderboard(
    content: Content,
    teams: Sequence[Row],
    submissions: Sequence[Row],
    catalogue: ItemLookup | None = None,
) -> Leaderboard:
    totals = {t["id"]: 0 for t in teams}
    answers: dict[str, list[TeamAnswer]] = {c.id: [] for c in content.challenges()}
    for s in submissions:
        if s["team_id"] not in totals or s["challenge_id"] not in answers:
            continue
        result, points = submission_points(content, s, catalogue)
        totals[s["team_id"]] += points
        answers[s["challenge_id"]].append(
            TeamAnswer(team_id=s["team_id"], result=result, points=points)
        )
    ordered = sorted(teams, key=lambda t: -totals[t["id"]])  # stable: creation order on ties
    scores = [
        TeamScore(
            team_id=t["id"],
            name=t["name"],
            color=t["color"],
            points=totals[t["id"]],
            rank=1 + sum(1 for other in totals.values() if other > totals[t["id"]]),
        )
        for t in ordered
    ]
    return Leaderboard(
        teams=scores,
        challenges=[
            ChallengeResult(challenge_id=cid, answers=team_answers)
            for cid, team_answers in answers.items()
        ],
    )
