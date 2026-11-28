"""Pydantic models for game content, plus the public (answer-free) view.

Teams are not content: they are created at runtime and live in the database.
"""

import re
from typing import Annotated, Literal, Self, TypeGuard

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

_SLUG = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check_slug(value: str) -> str:
    if not _SLUG.match(value):
        raise ValueError(f"{value!r} is not slug-like (lowercase letters, digits, '-' or '_')")
    return value


Slug = Annotated[str, Field(min_length=1, max_length=64)]
HexColor = Annotated[str, Field(pattern=_HEX.pattern)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _Identified(_Frozen):
    id: Slug

    @model_validator(mode="after")
    def _slug_id(self) -> Self:
        _check_slug(self.id)
        return self


# --- content (private) -------------------------------------------------------


# What a team hands in: typed text, a number, or a photo (shown as an icon in the app).
Kind = Literal["text", "number", "photo"]
# How a photo is judged: "llm" asks the vision model (unsure or failing -> the host), "none"
# counts as soon as it's uploaded, "host" waits for the host. The host can always overrule.
# Private, like a quiz answer.
PhotoJudge = Literal["llm", "none", "host"]


MAX_PHOTOS = 4

# When a team's answer stops being changeable: "never" (change it until time's up), "when_correct"
# (change it until it counts, then it's locked) or "on_submit" (one try; only an unreadable photo
# can be retaken).
Locks = Literal["never", "when_correct", "on_submit"]
# When a team sees whether it's right: "now" (as soon as it's checked) or "end" (when the round
# ends, so changeable answers can't be brute-forced). The host always sees verdicts at once.
Reveal = Literal["now", "end"]

# Points are on a scale of tens, so there's room between "easy" and "hard" (and for hunts to
# rank smoothly): a plain challenge is worth 10.

# Places for a guess: the closest team gets the first, the next the second, and so on; any team
# further back gets nothing.
GUESS_PLACES = (30, 10)
# Places for a race: the first team to get it right gets the first, the next the second, and so
# on; every team after that gets the last.
RACE_PLACES = (30, 20, 10)
HINT_COST = 10


def _descending(places: tuple[int, ...]) -> tuple[int, ...]:
    if list(places) != sorted(places, reverse=True):
        raise ValueError("places must not increase")
    if any(p < 0 for p in places):
        raise ValueError("places must not be negative")
    return places


# Points by finishing order (see RACE_PLACES): at least one place, never increasing.
RacePlaces = Annotated[tuple[int, ...], Field(min_length=1), AfterValidator(_descending)]


class _ChallengeBase(_Identified):
    prompt: str = Field(min_length=1)
    points: int | None = Field(default=None, ge=0)
    # Private until a team asks for it; asking costs the team `hint_cost` points.
    hint: str | None = Field(default=None, min_length=1)
    hint_cost: int = Field(default=HINT_COST, ge=0)
    # Private until the round ends: the answer to show when it's revealed, e.g. "KIVIK" for
    # "find the palindrome". Quiz and guess answers are shown without it (catalogue facts are
    # looked up); for finds and hunts it's the only answer there is besides what teams found.
    solution: str | None = Field(default=None, min_length=1, max_length=200)
    # Photo challenges: what each photo shows, in upload order, e.g. ("Price tag", "Team
    # selfie"). Empty means one photo. Price tags always come first.
    photos: tuple[Annotated[str, Field(min_length=1, max_length=40)], ...] = Field(
        default=(), max_length=MAX_PHOTOS
    )
    # None: the type's default (see `lock_mode` / `reveal_mode`).
    locks: Locks | None = None
    reveal: Reveal | None = None

    @property
    def photo_count(self) -> int:
        return max(1, len(self.photos))

    @property
    def lock_mode(self) -> Locks:
        """Finding something locks once it counts (races are decided by then); the rest can be
        changed until time's up."""
        if self.locks is not None:
            return self.locks
        kind: str = getattr(self, "type", "")
        return "when_correct" if kind in ("item", "first_correct") else "never"

    @property
    def reveal_mode(self) -> Reveal:
        """Questions with one right answer are revealed at the end; the rest right away."""
        if self.reveal is not None:
            return self.reveal
        kind: str = getattr(self, "type", "")
        return "end" if kind in ("quiz", "guess") else "now"

    @model_validator(mode="after")
    def _lock_and_reveal(self) -> Self:
        if self.lock_mode == "when_correct" and self.reveal_mode == "end":
            raise ValueError("locks='when_correct' would reveal the result: use reveal='now'")
        return self


class FirstCorrectChallenge(_ChallengeBase):
    type: Literal["first_correct"] = "first_correct"
    kind: Kind = "photo"
    # Points by the order teams got it right: 1st, 2nd, ... (everyone after gets the last).
    points_split: RacePlaces = RACE_PLACES
    # "Find X" photos are checked by the model by default. `criteria`: private judge guidance.
    judge: PhotoJudge = "llm"
    criteria: str | None = None


class BestByDeadlineChallenge(_ChallengeBase):
    type: Literal["best_by_deadline"] = "best_by_deadline"
    kind: Kind = "photo"
    rank: Literal["lowest", "highest"] | None = None  # None: admin judges
    # Creative photos count on upload by default. `criteria`: private judge guidance.
    judge: PhotoJudge = "none"
    criteria: str | None = None


# --- answers from the IKEA catalogue (see catalogue.py) ----------------------

ItemNo = Annotated[str, Field(pattern=r"^\d{8}$")]  # e.g. "00263850" (tag shows 002.638.50)

# What an `ItemFact` reads from the item. Numeric facts accept any answer containing that number
# ("£55", "55.00", "aisle 7" all match), text facts are compared like quiz answers.
ItemField = Literal[
    "price", "aisle", "aisle_bin", "quantity", "packages", "name", "type", "design", "measure"
]


class ItemFact(_Frozen):
    """An answer looked up in the loaded catalogue, so it follows the latest snapshot."""

    item_no: ItemNo
    field: ItemField


# What a `GameFact` reads from the game when a guess is scored.
GameFactName = Literal["players"]  # how many players have joined the game


class GameFact(_Frozen):
    """An answer read from the game itself when it's scored, e.g. how many players joined."""

    game: GameFactName


class ItemCheck(_Frozen):
    """Conditions an item must meet. Every condition that is set must hold."""

    max_price: float | None = Field(default=None, ge=0)
    min_price: float | None = Field(default=None, ge=0)
    in_stock: bool | None = True  # stock at the store > 0 (None: don't care)
    self_serve: bool | None = None  # has a self-serve aisle/bin (sets: any package has one)
    item_type: Literal["ART", "SPR"] | None = None  # single item or set
    name_pattern: str | None = None  # regex on the product name, case-insensitive
    type_contains: str | None = None  # e.g. "lamp" matches "Table lamp"
    category: str | None = None  # top-level category name, e.g. "Lighting"

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.name_pattern is not None:
            try:
                re.compile(self.name_pattern)
            except re.error as e:
                raise ValueError(f"name_pattern {self.name_pattern!r} is not a regex: {e}") from e
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price is above max_price")
        return self


class GuessChallenge(_ChallengeBase):
    """Teams type a number; the closest team wins (see `places`)."""

    type: Literal["guess"] = "guess"
    kind: Literal["number"] = "number"
    answer: float | ItemFact | GameFact
    places: Annotated[tuple[int, ...], Field(min_length=1)] = GUESS_PLACES

    @model_validator(mode="after")
    def _places(self) -> Self:
        _descending(self.places)
        return self


class QuizChallenge(_ChallengeBase):
    type: Literal["quiz"] = "quiz"
    kind: Literal["text"] = "text"
    answer: Annotated[str, Field(min_length=1)] | ItemFact
    accepted: tuple[str, ...] = ()
    # Private, like `answer`: how text answers are judged and extra guidance for the judge.
    judge: Literal["llm", "exact"] = "llm"
    criteria: str | None = None


class ItemChallenge(_ChallengeBase):
    """Teams answer with an item: its number (kind "text") or a photo of its price tag (kind
    "photo", read by the model, `judge` "host" skips it). Correct when the item passes `check`.
    With `points_split` it's a race, like `first_correct`."""

    type: Literal["item"] = "item"
    kind: Literal["text", "photo"] = "text"
    check: ItemCheck
    points_split: RacePlaces | None = None
    judge: Literal["llm", "host"] = "llm"
    criteria: str | None = None


class PriceHuntChallenge(_ChallengeBase):
    """Teams photograph a price tag; the cheapest (or dearest) item that passes `check` wins.

    The vision model reads the tag and the catalogue confirms the item and its price: the
    catalogue price counts, and a tag that disagrees goes to the host. Points are relative to
    the best team: it gets `points` (default 5), the others `points` x best / theirs (for
    "lowest"), rounded, at least 1. Ties share. Teams may send a better tag while the round
    runs; their latest photo counts. `judge` "host" skips the model (the host reads tags).
    """

    type: Literal["price_hunt"] = "price_hunt"
    kind: Literal["photo"] = "photo"
    rank: Literal["lowest", "highest"] = "lowest"
    # What's ranked: the item's price, or the saving on it (catalogue's previous price minus
    # its price; an item without one goes to the host).
    measure: Literal["price", "saving"] = "price"
    # Stock doesn't matter by default: a tag on the shelf counts even if the item just sold out.
    check: ItemCheck = ItemCheck(in_stock=None)
    judge: Literal["llm", "host"] = "llm"
    criteria: str | None = None


Challenge = Annotated[
    GuessChallenge
    | FirstCorrectChallenge
    | BestByDeadlineChallenge
    | QuizChallenge
    | ItemChallenge
    | PriceHuntChallenge,
    Field(discriminator="type"),
]
PhotoChallenge = (
    FirstCorrectChallenge | BestByDeadlineChallenge | PriceHuntChallenge | ItemChallenge
)
# Photo challenges whose first photo is a price tag the model reads.
TagChallenge = PriceHuntChallenge | ItemChallenge


def takes_photo(challenge: Challenge) -> TypeGuard[PhotoChallenge]:
    """Whether teams answer this challenge with a photo upload."""
    return isinstance(challenge, PhotoChallenge) and challenge.kind == "photo"


def race_split(challenge: Challenge) -> tuple[int, ...] | None:
    """Points by finishing order for a race (1st, 2nd, ...; the rest get the last)."""
    if isinstance(challenge, FirstCorrectChallenge | ItemChallenge):
        return challenge.points_split
    return None


class Round(_Identified):
    title: str = Field(min_length=1)
    minutes: int = Field(gt=0)
    double_points: bool = False
    challenges: tuple[Challenge, ...]


class Content(_Frozen):
    title: str = Field(min_length=1)
    rounds: tuple[Round, ...]

    @model_validator(mode="after")
    def _validate_unique(self) -> Self:
        _unique([r.id for r in self.rounds], "round id")
        _unique([c.id for c in self.challenges()], "challenge id")
        for c in self.challenges():
            if c.photos and not takes_photo(c):
                raise ValueError(f"{c.id}: only photo challenges take photos")
        return self

    def challenges(self) -> list[Challenge]:
        return [c for r in self.rounds for c in r.challenges]

    def challenge(self, challenge_id: str) -> Challenge | None:
        return next((c for c in self.challenges() if c.id == challenge_id), None)

    def item_refs(self) -> set[str]:
        """Catalogue item numbers the content's answers point at."""
        return {
            c.answer.item_no
            for c in self.challenges()
            if isinstance(c, QuizChallenge | GuessChallenge) and isinstance(c.answer, ItemFact)
        }

    def public(self) -> "PublicContent":
        return PublicContent(
            title=self.title,
            rounds=[
                PublicRound(
                    id=r.id,
                    title=r.title,
                    minutes=r.minutes,
                    double_points=r.double_points,
                    challenges=[_public_challenge(c) for c in r.challenges],
                )
                for r in self.rounds
            ],
        )


def _unique(values: list[str], what: str) -> None:
    seen: set[str] = set()
    for v in values:
        if v in seen:
            raise ValueError(f"duplicate {what}: {v!r}")
        seen.add(v)


# --- public view (no codes, no answers) --------------------------------------


class PublicChallenge(_Frozen):
    id: str
    type: Literal["guess", "first_correct", "best_by_deadline", "quiz", "item", "price_hunt"]
    kind: Kind
    prompt: str
    points: int | None = None
    points_split: tuple[int, ...] | None = None  # races: points by finishing order
    rank: Literal["lowest", "highest"] | None = None
    measure: Literal["price", "saving"] | None = None  # price hunts
    places: tuple[int, ...] | None = None  # guesses
    hint_cost: int | None = None  # None: no hint (the hint itself is never public)
    photos: list[str] = []  # labels for each photo to send; empty: one photo
    locks: Locks = "never"
    reveal: Reveal = "now"


class PublicRound(_Frozen):
    id: str
    title: str
    minutes: int
    double_points: bool
    challenges: list[PublicChallenge]


class PublicContent(_Frozen):
    title: str
    rounds: list[PublicRound]


def _public_challenge(c: Challenge) -> PublicChallenge:
    base = PublicChallenge(
        id=c.id,
        type=c.type,
        kind=c.kind,
        prompt=c.prompt,
        points=c.points,
        points_split=race_split(c),
        hint_cost=c.hint_cost if c.hint else None,
        photos=list(c.photos),
        locks=c.lock_mode,
        reveal=c.reveal_mode,
    )
    match c:
        case PriceHuntChallenge():
            return base.model_copy(update={"rank": c.rank, "measure": c.measure})
        case BestByDeadlineChallenge():
            return base.model_copy(update={"rank": c.rank})
        case GuessChallenge():
            return base.model_copy(update={"places": c.places})
        case _:
            return base
