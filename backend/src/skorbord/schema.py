"""Pydantic models for game content, plus the public (answer-free) view."""

import re
from typing import Annotated, Literal, Self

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


class Team(_Identified):
    name: str = Field(min_length=1)
    code: str = Field(min_length=1, description="Join PIN. Never exposed publicly.")
    color: HexColor


class _ChallengeBase(_Identified):
    prompt: str = Field(min_length=1)
    points: int | None = Field(default=None, ge=0)


class GuessChallenge(_ChallengeBase):
    type: Literal["guess"] = "guess"
    answer: float


class FirstCorrectChallenge(_ChallengeBase):
    type: Literal["first_correct"] = "first_correct"
    # (points for the first correct team, points for the others)
    points_split: tuple[int, int] = (3, 1)


class BestByDeadlineChallenge(_ChallengeBase):
    type: Literal["best_by_deadline"] = "best_by_deadline"
    rank: Literal["lowest", "highest"] | None = None  # None: admin judges


class QuizChallenge(_ChallengeBase):
    type: Literal["quiz"] = "quiz"
    answer: str = Field(min_length=1)
    accepted: tuple[str, ...] = ()


Challenge = Annotated[
    GuessChallenge | FirstCorrectChallenge | BestByDeadlineChallenge | QuizChallenge,
    Field(discriminator="type"),
]


class Round(_Identified):
    title: str = Field(min_length=1)
    minutes: int = Field(gt=0)
    double_points: bool = False
    challenges: tuple[Challenge, ...]


class Game(_Frozen):
    title: str = Field(min_length=1)
    teams: tuple[Team, ...]
    rounds: tuple[Round, ...]

    @model_validator(mode="after")
    def _validate_unique(self) -> Self:
        if not self.teams:
            raise ValueError("a game needs at least one team")
        _unique([t.id for t in self.teams], "team id")
        _unique([t.code for t in self.teams], "team code")
        _unique([r.id for r in self.rounds], "round id")
        _unique([c.id for c in self.challenges()], "challenge id")
        return self

    def challenges(self) -> list[Challenge]:
        return [c for r in self.rounds for c in r.challenges]

    def challenge(self, challenge_id: str) -> Challenge | None:
        return next((c for c in self.challenges() if c.id == challenge_id), None)

    def public(self) -> "PublicGame":
        return PublicGame(
            title=self.title,
            teams=[PublicTeam(id=t.id, name=t.name, color=t.color) for t in self.teams],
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


class PublicTeam(_Frozen):
    id: str
    name: str
    color: str


class PublicChallenge(_Frozen):
    id: str
    type: Literal["guess", "first_correct", "best_by_deadline", "quiz"]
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


class PublicGame(_Frozen):
    title: str
    teams: list[PublicTeam]
    rounds: list[PublicRound]


def _public_challenge(c: Challenge) -> PublicChallenge:
    base = PublicChallenge(id=c.id, type=c.type, prompt=c.prompt, points=c.points)
    match c:
        case FirstCorrectChallenge():
            return base.model_copy(update={"points_split": c.points_split})
        case BestByDeadlineChallenge():
            return base.model_copy(update={"rank": c.rank})
        case _:
            return base
