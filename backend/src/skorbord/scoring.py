"""Pure scoring logic. Correctness and points are derived from content + stored submissions."""

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence, Set
from typing import Any, Protocol

from skorbord.models import (
    CatalogueItem,
    CatalogueLocation,
    ChallengeResult,
    DecidedBy,
    Leaderboard,
    Result,
    TeamAnswer,
    TeamScore,
)
from skorbord.schema import (
    Challenge,
    Content,
    GameFact,
    GameFactName,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
    race_split,
    takes_photo,
)

DEFAULT_POINTS = 10
PRICE_HUNT_POINTS = 50  # the best team's points in a price hunt unless `points` says otherwise
# What `GameFact` answers read from the game when it's scored (see views.game_facts).
type GameFacts = Mapping[GameFactName, float]
# Judgements made by checking the catalogue (no model) carry this model-name prefix.
CATALOGUE_MODEL = "catalogue"

# Numeric facts and how many numbers an answer to each has ("aisle 7, bin 3": two).
_NUMERIC_FACTS = {"price": 1, "quantity": 1, "packages": 1, "aisle": 1, "aisle_bin": 2}
_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


class Row(Protocol):
    """Anything indexable by column name (sqlite3.Row, dict)."""

    def __getitem__(self, key: str, /) -> Any: ...


def clean(text: str) -> str:
    """Text as typed, minus tricks: NFKC (full-width letters, ligatures), control characters
    as spaces, invisible ones (zero-width, bidi marks and overrides) dropped, whitespace
    collapsed."""
    text = unicodedata.normalize("NFKC", text)
    kept = (" " if unicodedata.category(ch) == "Cc" else ch for ch in text)
    return " ".join("".join(ch for ch in kept if unicodedata.category(ch) != "Cf").split())


def normalize(text: str) -> str:
    """Clean, casefold, turn punctuation into spaces, collapse whitespace."""
    return " ".join(_NON_WORD.sub(" ", clean(text).casefold()).split())


def is_exact(challenge: QuizChallenge, answer: str | None) -> bool:
    """Whether the answer equals the expected one (or an alternate) after normalizing.

    An answer that points at a catalogue item has no fixed text; only `accepted` counts here.
    """
    texts = [
        *challenge.accepted,
        *([challenge.answer] if isinstance(challenge.answer, str) else []),
    ]
    return normalize(answer or "") in {normalize(a) for a in texts}


def needs_judgement(challenge: Challenge, submission: Row) -> bool:
    """Whether a verdict has to be recorded for this submission: by the catalogue (items) or
    the model (non-exact quiz answers and photos with an llm judge)."""
    if takes_photo(challenge):
        return challenge.judge == "llm" and bool(submission["photo_path"])
    if isinstance(challenge, ItemChallenge):
        return True
    if isinstance(challenge, GuessChallenge):
        return isinstance(challenge.answer, ItemFact)
    if not isinstance(challenge, QuizChallenge) or is_exact(challenge, submission["answer"]):
        return False
    return challenge.judge == "llm" or isinstance(challenge.answer, ItemFact)


def _model_result(judgement: Row | None) -> tuple[Result, DecidedBy | None]:
    if judgement is None:
        return "checking", None
    by: DecidedBy = "catalogue" if str(judgement["model"]).startswith(CATALOGUE_MODEL) else "model"
    match judgement["verdict"]:
        case "correct":
            return "correct", by
        case "incorrect" if judgement["retake"]:
            return "retake", None
        case "incorrect":
            return "incorrect", by
        case _:
            return "review", None


def numbers(text: str) -> list[float]:
    """Numbers in an answer, ignoring thousands commas: "£1,299.50 or 7" -> [1299.5, 7.0]."""
    return [float(n) for n in _NUMBER.findall(text.replace(",", ""))]


def _all_locations(item: CatalogueItem) -> list[CatalogueLocation]:
    return [*item.locations, *(loc for p in item.packages for loc in p.locations)]


def aisle_bins(item: CatalogueItem) -> list[tuple[int, int | None]]:
    """(aisle, bin) for each self-serve location, packages of a set included."""
    return [
        (int(loc.aisle), int(loc.bin) if loc.bin and loc.bin.isdigit() else None)
        for loc in _all_locations(item)
        if loc.aisle and loc.aisle.isdigit()
    ]


# Words that make an answer two answers, or not quite one ("55 or 60", "maybe aisle 7").
_HEDGE = re.compile(r"\b(or|maybe|perhaps|probably|possibly|either|might|unsure)\b|\?")


def is_hedged(given: str) -> bool:
    return _HEDGE.search(given.casefold()) is not None


def fact_matches(fact: ItemFact, item: CatalogueItem, given: str) -> bool | None:
    """Whether `given` states `fact` about `item`; None if the catalogue lacks that fact.

    A numeric fact matches only an answer with exactly the numbers it needs and no hedging:
    "aisle 7" does, "aisle 7 or 8" and "aisle 7, bin 3, or 9" don't (the model judges those).
    """
    got = numbers(given)
    if fact.field in _NUMERIC_FACTS and (is_hedged(given) or len(got) > _NUMERIC_FACTS[fact.field]):
        return False
    match fact.field:
        case "price" | "quantity" | "packages":
            want = fact_number(fact, item)
            if want is None:
                return None
            return bool(got) and abs(got[0] - want) < 0.005
        case "aisle":
            aisles = {a for a, _ in aisle_bins(item)}
            return (int(got[0]) in aisles if got else False) if aisles else None
        case "aisle_bin":
            pairs = set(aisle_bins(item))
            if not pairs:
                return None
            return len(got) >= 2 and (int(got[0]), int(got[1])) in pairs
        case _:
            text: str | None = getattr(item, fact.field)
            return None if text is None else normalize(given) == normalize(text)


def fact_number(fact: ItemFact, item: CatalogueItem) -> float | None:
    """A numeric fact about `item` (price, stock, packages of a set), None if not numeric or
    the catalogue doesn't have it."""
    match fact.field:
        case "price":
            return item.price_gbp
        case "quantity":
            return None if item.quantity is None else float(item.quantity)
        case "packages":
            return float(len(item.packages)) if item.packages else None
        case _:
            return None


def saving(item: CatalogueItem) -> float | None:
    """How much cheaper the item is than its previous price, if the catalogue has one."""
    was, now = item.previous_price_gbp, item.price_gbp
    if was is None or now is None or was <= now:
        return None
    return round(was - now, 2)


def format_number(field: str | None, value: float) -> str:
    """A revealed number: prices in pounds ("£0.25"), anything else as plainly as possible."""
    return f"£{value:.2f}" if field == "price" else f"{value:g}"


def fact_text(fact: ItemFact, item: CatalogueItem) -> str | None:
    """How `fact` about `item` reads when it's revealed ("£55.00", "Aisle 7, bin 3"); None if
    the catalogue doesn't have it."""
    match fact.field:
        case "price" | "quantity" | "packages":
            value = fact_number(fact, item)
            return None if value is None else format_number(fact.field, value)
        case "aisle":
            aisles = sorted({a for a, _ in aisle_bins(item)})
            return ("Aisle " + " or ".join(map(str, aisles))) if aisles else None
        case "aisle_bin":
            pairs = sorted(set(aisle_bins(item)), key=lambda p: (p[0], p[1] or 0))
            if not pairs:
                return None
            return " or ".join(
                f"Aisle {a}, bin {b}" if b is not None else f"Aisle {a}" for a, b in pairs
            )
        case _:
            text: str | None = getattr(item, fact.field)
            return text


def first_number(text: str | None) -> float | None:
    found = numbers(text or "")
    return found[0] if found else None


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
    if check.self_serve is not None and bool(aisle_bins(item)) != check.self_serve:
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


def decide(
    challenge: Challenge, submission: Row, judgement: Row | None
) -> tuple[Result, DecidedBy | None]:
    """Result and who decided it. Host > exact match > model verdict; else checking/review.

    Photos: host > the challenge's `judge` ("llm": the model's verdict, "none": counts on
    upload, "host": waits for the host).
    """
    status = submission["status"]
    if takes_photo(challenge) and submission["photo_path"]:
        if status == "approved":
            return "correct", "host"
        if status == "rejected":
            return "incorrect", "host"
        if challenge.judge == "llm":
            return _model_result(judgement)
        return ("correct", "auto") if challenge.judge == "none" else ("review", None)
    if not isinstance(challenge, QuizChallenge | ItemChallenge | GuessChallenge):
        return "pending", None
    if status == "approved":
        return "correct", "host"
    if status == "rejected":
        return "incorrect", "host"
    if isinstance(challenge, GuessChallenge) and not isinstance(challenge.answer, ItemFact):
        # Every guess counts; how close it is decides the points (score_submissions).
        return "correct", "auto"
    if isinstance(challenge, QuizChallenge):
        if is_exact(challenge, submission["answer"]):
            return "correct", "exact"
        if challenge.judge == "exact" and isinstance(challenge.answer, str):
            return "incorrect", "exact"
    return _model_result(judgement)  # the model's or the catalogue's verdict


def points_for(rnd: Round, challenge: Challenge, result: Result) -> int:
    """Only a correct result scores; checking and review score nothing until decided."""
    if result != "correct":
        return 0
    points = DEFAULT_POINTS if challenge.points is None else challenge.points
    return points * 2 if rnd.double_points else points


def round_of(content: Content, challenge_id: str) -> Round | None:
    return next(
        (r for r in content.rounds if any(c.id == challenge_id for c in r.challenges)), None
    )


def submission_points(
    content: Content, submission: Row, judgement: Row | None = None
) -> tuple[Result, int]:
    """Result and points for one stored submission (unknown challenges score nothing)."""
    rnd = round_of(content, submission["challenge_id"])
    challenge = content.challenge(submission["challenge_id"])
    if rnd is None or challenge is None:
        return "pending", 0
    result, _ = decide(challenge, submission, judgement)
    return result, points_for(rnd, challenge, result)


def latest_only[R: Row](submissions: Sequence[R]) -> list[R]:
    """Each team's latest submission per challenge, keeping submission order.

    A rejected photo can be retried; the retry replaces it for scoring. Every attempt stays
    stored (the host's log and the gallery still show them).
    """
    seen: set[tuple[str, str]] = set()
    kept: list[R] = []
    for s in reversed(submissions):
        key = (s["team_id"], s["challenge_id"])
        if key not in seen:
            seen.add(key)
            kept.append(s)
    return kept[::-1]


def can_change(challenge: Challenge, latest: Row, judgement: Row | None) -> bool:
    """Whether a team may replace its latest answer (while the round runs). Never while it's
    still being checked; then per the challenge's `lock_mode`. Every attempt stays stored."""
    result = decide(challenge, latest, judgement)[0]
    if challenge.lock_mode == "never":
        return True  # the latest counts, so a newer answer may replace one being checked
    if result == "checking":
        return False  # the lock depends on this verdict
    if challenge.lock_mode == "when_correct":
        return result != "correct"
    return result == "retake"  # on_submit: only an unreadable photo can be taken again


def guess_points(challenge: GuessChallenge, distances: Sequence[float | None]) -> list[int]:
    """Points for each guess by how close it is: the closest gets `places[0]`, the next
    `places[1]`, and so on (ties share the better place), the rest nothing. A guess with no
    known distance (the host approved it anyway) gets the last place's points."""
    known = [d for d in distances if d is not None]
    out = []
    for d in distances:
        if d is None:
            out.append(challenge.places[-1])
            continue
        place = sum(1 for other in known if other < d)
        out.append(challenge.places[place] if place < len(challenge.places) else 0)
    return out


def guess_target(
    challenge: GuessChallenge, judgement: Row | None, facts: GameFacts
) -> float | None:
    """The number a guess is measured against: the content's, the game's (a GameFact) or the
    catalogue's (an ItemFact, as its verdict recorded it)."""
    answer = challenge.answer
    if isinstance(answer, GameFact):
        return facts.get(answer.game)
    if isinstance(answer, ItemFact):
        return judgement["value"] if judgement is not None else None
    return answer


def guess_distance(
    challenge: GuessChallenge, submission: Row, judgement: Row | None, facts: GameFacts
) -> float | None:
    """How far the guess is from the answer (see guess_target)."""
    target = guess_target(challenge, judgement, facts)
    guess = first_number(submission["answer"])
    return None if target is None or guess is None else abs(guess - target)


def hunt_value(challenge: PriceHuntChallenge, judgement: Row | None) -> float | None:
    """What a price hunt entry is ranked by: the price, or the saving on the item."""
    if judgement is None:
        return None
    value: float | None = judgement["price_gbp" if challenge.measure == "price" else "value"]
    return value


def race_points(places: Sequence[int], submissions: Sequence[Row]) -> list[int]:
    """Points by finishing order (server time of each correct submission): the earliest gets
    `places[0]`, the next `places[1]`, and so on; every team after that gets the last. Ties
    share the better place."""
    out = []
    for s in submissions:
        place = sum(1 for other in submissions if other["created_at"] < s["created_at"])
        out.append(places[min(place, len(places) - 1)])
    return out


def price_hunt_points(challenge: PriceHuntChallenge, prices: Sequence[float | None]) -> list[int]:
    """Points for each correct entry of a price hunt, relative to the best price found.

    The best gets `points` (default PRICE_HUNT_POINTS); the others `points` x best / theirs
    (cheapest wins) or theirs / best (dearest wins), rounded half up, at least 1. Ties share.
    An entry without a known price (the host approved it anyway) gets 1.
    """
    top = PRICE_HUNT_POINTS if challenge.points is None else challenge.points
    known = [p for p in prices if p is not None and p > 0]
    if not known:
        return [min(1, top) for _ in prices]
    best = min(known) if challenge.rank == "lowest" else max(known)
    out = []
    for p in prices:
        if p is None or p <= 0:
            out.append(min(1, top))
            continue
        ratio = best / p if challenge.rank == "lowest" else p / best
        out.append(max(min(1, top), math.floor(top * ratio + 0.5)))
    return out


def score_submissions(
    content: Content,
    submissions: Sequence[Row],
    judgements: Mapping[str, Row] | None = None,
    facts: GameFacts | None = None,
) -> dict[str, tuple[Result, int]]:
    """Result and points for each submission (pass each team's latest per challenge).

    Most points depend only on the submission; price hunts, guesses and races compare teams.
    Guesses at a GameFact are measured against `facts`.
    """
    facts = facts or {}
    judgements = judgements or {}
    scores: dict[str, tuple[Result, int]] = {}
    compared: dict[str, list[Row]] = {}
    for s in submissions:
        result, points = submission_points(content, s, judgements.get(s["id"]))
        scores[s["id"]] = (result, points)
        challenge = content.challenge(s["challenge_id"])
        ranked = isinstance(challenge, PriceHuntChallenge | GuessChallenge)
        if challenge is not None and result == "correct" and (ranked or race_split(challenge)):
            compared.setdefault(challenge.id, []).append(s)
    for challenge_id, entries in compared.items():
        challenge = content.challenge(challenge_id)
        rnd = round_of(content, challenge_id)
        assert challenge is not None
        assert rnd is not None
        found = [judgements.get(s["id"]) for s in entries]
        if isinstance(challenge, PriceHuntChallenge):
            values = [hunt_value(challenge, j) for j in found]
            points_list = price_hunt_points(challenge, values)
        elif isinstance(challenge, GuessChallenge):
            distances = [
                guess_distance(challenge, s, j, facts) for s, j in zip(entries, found, strict=True)
            ]
            points_list = guess_points(challenge, distances)
        else:
            split = race_split(challenge)
            assert split is not None
            points_list = race_points(split, entries)
        for s, points in zip(entries, points_list, strict=True):
            scores[s["id"]] = ("correct", points * 2 if rnd.double_points else points)
    return scores


def hint_costs(content: Content, hints: Sequence[Row]) -> dict[str, int]:
    """Points each team lost to hints (challenges no longer in the content cost nothing)."""
    costs: dict[str, int] = {}
    for h in hints:
        challenge = content.challenge(h["challenge_id"])
        if challenge is not None and challenge.hint:
            costs[h["team_id"]] = costs.get(h["team_id"], 0) + challenge.hint_cost
    return costs


def adjustment_totals(adjustments: Sequence[Row]) -> dict[str, int]:
    """Net points the host gave each team."""
    totals: dict[str, int] = {}
    for a in adjustments:
        totals[a["team_id"]] = totals.get(a["team_id"], 0) + a["points"]
    return totals


def mark_first(challenge: Challenge | None, answers: list[TeamAnswer]) -> list[TeamAnswer]:
    """Flag the team(s) holding first place in a race: the most points among the correct
    answers (ties share it). Not a race, or every place scores the same: nobody is."""
    places = race_split(challenge) if challenge is not None else None
    if places is None or min(places) == max(places):
        return answers
    top = max((a.points for a in answers if a.result == "correct"), default=0)
    if top <= 0:
        return answers
    return [
        a.model_copy(update={"first": True}) if a.result == "correct" and a.points == top else a
        for a in answers
    ]


def leaderboard(
    content: Content,
    teams: Sequence[Row],
    submissions: Sequence[Row],
    judgements: Mapping[str, Row] | None = None,
    hints: Sequence[Row] = (),
    hidden: Set[str] = frozenset(),
    adjustments: Sequence[Row] = (),
    facts: GameFacts | None = None,
) -> Leaderboard:
    """Totals and every team's result per challenge. Challenges in `hidden` (revealed at the
    end of a round that's still running) show as "hidden" and don't count yet. Host
    adjustments count at once."""
    costs = hint_costs(content, hints)
    adjusted = adjustment_totals(adjustments)
    totals = {t["id"]: adjusted.get(t["id"], 0) - costs.get(t["id"], 0) for t in teams}
    answers: dict[str, list[TeamAnswer]] = {c.id: [] for c in content.challenges()}
    latest = latest_only(submissions)
    by_submission = score_submissions(content, latest, judgements, facts)
    for s in latest:
        if s["team_id"] not in totals or s["challenge_id"] not in answers:
            continue
        result, points = by_submission[s["id"]]
        if s["challenge_id"] in hidden:
            result, points = "hidden", 0
        totals[s["team_id"]] += points
        answers[s["challenge_id"]].append(
            TeamAnswer(team_id=s["team_id"], result=result, points=points)
        )
    for challenge_id, team_answers in answers.items():
        answers[challenge_id] = mark_first(content.challenge(challenge_id), team_answers)
    ordered = sorted(teams, key=lambda t: -totals[t["id"]])  # stable: creation order on ties
    scores = [
        TeamScore(
            team_id=t["id"],
            name=t["name"],
            color=t["color"],
            points=totals[t["id"]],
            hint_points=costs.get(t["id"], 0),
            adjust_points=adjusted.get(t["id"], 0),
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
