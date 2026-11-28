"""API request/response models (frozen; the frontend types are generated from these)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from skorbord.schema import HexColor, PublicRound

ReviewDecision = Literal["approved", "rejected", "clear"]
Phase = Literal["lobby", "playing", "break", "finished"]

GameTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
PlayerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


# --- request bodies ----------------------------------------------------------


class CreateGameBody(_Model):
    title: GameTitle | None = None


class JoinBody(_Model):
    name: PlayerName


class CreateTeamBody(_Model):
    name: TeamName
    color: HexColor | None = None


class UpdateTeamBody(_Model):
    name: TeamName | None = None
    color: HexColor | None = None


class ExtendBody(_Model):
    minutes: int = Field(ge=1, le=30)


class SubmitBody(_Model):
    challenge_id: str
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ReviewBody(_Model):
    decision: ReviewDecision


# --- responses ---------------------------------------------------------------


class Clock(_Model):
    phase: Phase
    round_id: str | None
    round_started_at: datetime | None
    deadline: datetime | None
    next_round_id: str | None
    server_now: datetime


class CreatedGame(_Model):
    game_id: str
    admin_token: str


class PlayerView(_Model):
    id: str
    name: str


class TeamSummary(_Model):
    id: str
    name: str
    color: str


class TeamView(TeamSummary):
    players: list[PlayerView]


class GameView(_Model):
    id: str
    title: str
    rounds: list[PublicRound]
    teams: list[TeamView]
    clock: Clock


class JoinInfo(_Model):
    game_id: str
    game_title: str
    team: TeamSummary
    phase: Phase


class Session(_Model):
    token: str
    player_id: str
    game_id: str
    team_id: str


class Me(_Model):
    player_id: str
    name: str
    game_id: str
    team_id: str


class AdminTeam(TeamSummary):
    invite_code: str
    players: list[PlayerView]


class AdminView(_Model):
    teams: list[AdminTeam]


# "checking": the model is still judging; "review": the host has to decide.
Result = Literal["correct", "incorrect", "checking", "review", "pending"]
Verdict = Literal["correct", "incorrect", "unsure", "error"]
DecidedBy = Literal["host", "model", "exact"]


class MySubmission(_Model):
    id: str
    challenge_id: str
    answer: str
    player_id: str
    player_name: str
    result: Result
    points: int
    created_at: datetime


class TeamScore(_Model):
    team_id: str
    name: str
    color: str
    points: int
    rank: int


class TeamAnswer(_Model):
    """That a team answered a challenge and how it went; never the answer text."""

    team_id: str
    result: Result
    points: int


class ChallengeResult(_Model):
    challenge_id: str
    answers: list[TeamAnswer]  # in submission order


class Leaderboard(_Model):
    teams: list[TeamScore]
    challenges: list[ChallengeResult]


class JudgedAnswer(_Model):
    """One text answer in the host's judging log (admin only: includes the answer text)."""

    submission_id: str
    challenge_id: str
    team_id: str
    player_name: str
    answer: str
    result: Result
    verdict: Verdict | None
    reason: str | None
    decided_by: DecidedBy | None
    created_at: datetime
