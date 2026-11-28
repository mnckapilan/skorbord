"""Pydantic models for game content, plus the public (answer-free) view.

Teams are not content: they are created at runtime and live in the database.
"""

import re
from typing import Annotated, Literal, Self, TypeGuard

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class _ChallengeBase(_Identified):
    prompt: str = Field(min_length=1)
    points: int | None = Field(default=None, ge=0)


class GuessChallenge(_ChallengeBase):
    type: Literal["guess"] = "guess"
    kind: Literal["number"] = "number"
    answer: float


class FirstCorrectChallenge(_ChallengeBase):
    type: Literal["first_correct"] = "first_correct"
    kind: Kind = "photo"
    # (points for the first correct team, points for the others)
    points_split: tuple[int, int] = (3, 1)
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
ItemField = Literal["price", "aisle", "aisle_bin", "quantity", "name", "type", "design", "measure"]


class ItemFact(_Frozen):
    """An answer looked up in the loaded catalogue, so it follows the latest snapshot."""

    item_no: ItemNo
    field: ItemField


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


class QuizChallenge(_ChallengeBase):
    type: Literal["quiz"] = "quiz"
    kind: Literal["text"] = "text"
    answer: Annotated[str, Field(min_length=1)] | ItemFact
    accepted: tuple[str, ...] = ()
    # Private, like `answer`: how text answers are judged and extra guidance for the judge.
    judge: Literal["llm", "exact"] = "llm"
    criteria: str | None = None


class ItemChallenge(_ChallengeBase):
    """Teams answer with an item number; it is correct when the item passes `check`."""

    type: Literal["item"] = "item"
    kind: Literal["text"] = "text"
    check: ItemCheck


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
PhotoChallenge = FirstCorrectChallenge | BestByDeadlineChallenge | PriceHuntChallenge


def takes_photo(challenge: Challenge) -> TypeGuard[PhotoChallenge]:
    """Whether teams answer this challenge with a photo upload."""
    return isinstance(challenge, PhotoChallenge) and challenge.kind == "photo"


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
            if isinstance(c, QuizChallenge) and isinstance(c.answer, ItemFact)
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
    points_split: tuple[int, int] | None = None
    rank: Literal["lowest", "highest"] | None = None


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
    base = PublicChallenge(id=c.id, type=c.type, kind=c.kind, prompt=c.prompt, points=c.points)
    match c:
        case FirstCorrectChallenge():
            return base.model_copy(update={"points_split": c.points_split})
        case BestByDeadlineChallenge() | PriceHuntChallenge():
            return base.model_copy(update={"rank": c.rank})
        case _:
            return base
