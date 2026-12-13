"""API request/response models (frozen; the frontend types are generated from these)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from skorbord.schema import HexColor, PublicRound

ReviewDecision = Literal["approved", "rejected", "clear"]
Phase = Literal["lobby", "playing", "break", "finished"]

GameTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
# A phone's own id for one send (a join, an answer): resending with the same id after a lost
# reply returns what was stored the first time. Random, so it can't be guessed.
RequestId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,64}$")]
PlayerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


# --- request bodies ----------------------------------------------------------


class CreateGameBody(_Model):
    title: GameTitle


class JoinBody(_Model):
    name: PlayerName
    request_id: RequestId | None = None


class CreateTeamBody(_Model):
    name: TeamName
    color: HexColor | None = None


class PickTeamBody(_Model):
    """Join (or switch to) a team that exists."""

    team_id: str


class NewTeamBody(_Model):
    """Start a team and join it."""

    name: TeamName


class MovePlayerBody(_Model):
    team_id: str


class UpdateTeamBody(_Model):
    name: TeamName | None = None
    color: HexColor | None = None


class ExtendBody(_Model):
    minutes: int = Field(ge=1, le=30)


class HintBody(_Model):
    challenge_id: str


class SubmitBody(_Model):
    challenge_id: str
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    request_id: RequestId | None = None


class ReviewBody(_Model):
    decision: ReviewDecision


MAX_ADJUSTMENT = 500


class AdjustBody(_Model):
    """Points the host gives (positive) or takes (negative) from a team, with a reason everyone
    sees in the results."""

    team_id: str
    points: int = Field(ge=-MAX_ADJUSTMENT, le=MAX_ADJUSTMENT)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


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
    # Joined the game, not in a team yet.
    unassigned: list[PlayerView]
    clock: Clock


class JoinInfo(_Model):
    game_id: str
    game_title: str
    phase: Phase


class Session(_Model):
    token: str
    player_id: str
    game_id: str
    team_id: str | None


class Me(_Model):
    player_id: str
    name: str
    game_id: str
    team_id: str | None
    # The game's join code, so a player can bring friends in. Never on a public endpoint.
    join_code: str
    # Whether you may pick or start a team now: not while a round runs (unless you have none
    # yet), and not once the game is over.
    can_change_team: bool


class AdminTeam(TeamSummary):
    players: list[PlayerView]


class AdminView(_Model):
    join_code: str
    teams: list[AdminTeam]
    unassigned: list[PlayerView]


# "checking": the model is still judging; "review": the host has to decide; "retake": the photo
# couldn't be read (e.g. a blurry price tag) and the team should take it again; "hidden": saved,
# the result is revealed when the round ends.
Result = Literal["correct", "incorrect", "checking", "review", "retake", "pending", "hidden"]
Verdict = Literal["correct", "incorrect", "unsure", "error"]
# "auto": a photo that counts as soon as it is uploaded. "catalogue": checked against the IKEA
# catalogue without the model.
DecidedBy = Literal["host", "model", "exact", "auto", "catalogue"]


class MySubmission(_Model):
    id: str
    challenge_id: str
    answer: str | None  # None for a photo
    photo_url: str | None  # only ever your own team's (or, for the host, any team's)
    photo_urls: list[str] = []  # every photo, in upload order (photo_url is the first)
    player_id: str
    player_name: str
    result: Result
    points: int
    # The catalogue item your answer was matched to, e.g. "NOJIG Organiser · £0.25".
    found: str | None = None
    can_change: bool = False  # your team may replace it now (the round runs and it isn't locked)
    attempts: int = 1  # how many answers your team sent for this challenge (all are kept)
    created_at: datetime


class TakenHint(_Model):
    """A hint your team asked for (only ever shown to that team)."""

    challenge_id: str
    hint: str
    cost: int
    player_name: str
    created_at: datetime


class TeamScore(_Model):
    team_id: str
    name: str
    color: str
    points: int  # after hints
    hint_points: int = 0  # points lost to hints
    adjust_points: int = 0  # points the host gave (or, negative, took)
    rank: int


class TeamAnswer(_Model):
    """That a team answered a challenge and how it went; never the answer text."""

    team_id: str
    result: Result
    points: int
    # Races: whether this team holds first place (the earliest right answer; ties share it).
    first: bool = False


class ChallengeResult(_Model):
    challenge_id: str
    answers: list[TeamAnswer]  # in submission order


class Leaderboard(_Model):
    teams: list[TeamScore]
    challenges: list[ChallengeResult]


# What a feed event is: a team scored on a challenge ("correct"), placed in a race ("race"), or
# holds a place on a price hunt or guess ("ranked"); or the host gave or took points ("host").
FeedKind = Literal["correct", "race", "ranked", "host"]


class FeedEvent(_Model):
    """Something everyone may see happen, for notifications: only results that show at once
    (never one revealed at the end of a round) and host points. Never an answer, a photo, a
    price or the item a team found."""

    # Stable while the event stands, so a phone can tell new events from ones it has shown.
    id: str
    kind: FeedKind
    team_id: str
    challenge_id: str | None = None  # None for host points
    points: int
    # Races and ranked challenges: the team's place now (1 = first or best; ties share).
    place: int | None = None
    reason: str | None = None  # host points: why
    at: datetime


class Feed(_Model):
    events: list[FeedEvent]  # newest first


class JudgedAnswer(_Model):
    """One answer or photo in the host's judging log (admin only: includes the answer)."""

    submission_id: str
    challenge_id: str
    team_id: str
    player_name: str
    answer: str | None  # None for a photo
    photo_url: str | None
    photo_urls: list[str] = []
    result: Result
    verdict: Verdict | None
    reason: str | None
    # Who gave `verdict`: the model, or a check against the IKEA catalogue.
    source: Literal["model", "catalogue"] | None = None
    decided_by: DecidedBy | None
    # The catalogue item the answer is about (the item named, or the one an answer points at),
    # and the price that counts in a price hunt.
    item: "CatalogueItem | None" = None
    price_gbp: float | None = None
    # The catalogue number the answer was scored with: a guess's target, a hunt's saving.
    value: float | None = None
    created_at: datetime


class GalleryPhoto(_Model):
    submission_id: str
    team_id: str
    photo_url: str
    photo_urls: list[str] = []  # every photo of the submission (photo_url is the first)
    counted: bool  # False for a photo the host rejected (kept for the fun of it)


class GalleryChallenge(_Model):
    challenge_id: str
    photos: list[GalleryPhoto]  # in upload order


class Gallery(_Model):
    """Every photo taken, rejected ones too, by challenge in game order. Only after the game."""

    challenges: list[GalleryChallenge]


class Adjustment(_Model):
    """Points the host gave or took, and why. Public: the reason shows in the results."""

    id: str
    team_id: str
    points: int
    reason: str
    created_at: datetime


# --- results (revealed when a round ends) ------------------------------------


class RecapEntry(_Model):
    """One team's answer to a challenge, revealed once its round is over."""

    team_id: str
    player_name: str
    answer: str | None  # what they typed (None for a photo)
    # Photos only once the game is over (like the gallery); until then this stays empty.
    photo_urls: list[str] = []
    # The catalogue item they found, for finds and hunts, e.g. "KIVIK Sofa · £550.00".
    found: str | None = None
    value: float | None = None  # a guess's number, a hunt's price (or saving)
    off_by: float | None = None  # how far a guess was from the answer
    result: Result
    points: int
    attempts: int = 1
    hint: bool = False  # the team took this challenge's hint
    created_at: datetime


class RecapChallenge(_Model):
    challenge_id: str
    answer: str | None  # the right answer, e.g. "£0.25" (None: any find that passes counts)
    answer_item: str | None = None  # the catalogue item behind it, e.g. "NOJIG Organiser · £0.25"
    hint: str | None = None
    entries: list[RecapEntry]  # most points first, then the earliest


class RecapRound(_Model):
    round_id: str
    challenges: list[RecapChallenge]


class Recap(_Model):
    """Answers and every team's entries for the rounds that are over, in game order."""

    rounds: list[RecapRound]
    adjustments: list[Adjustment]
    photos: bool  # whether photos are included (only once the game is over)


# --- IKEA catalogue (admin only) ---------------------------------------------


class CatalogueLocation(_Model):
    area: str | None  # e.g. "Self serve furniture area", "Markethall", "Showroom"
    aisle: str | None  # self-serve only
    bin: str | None


class CataloguePackage(_Model):
    """One package of a set (sets have no aisle of their own; their packages do)."""

    item_no: str
    name: str | None
    type: str | None
    quantity: int | None
    locations: list[CatalogueLocation]


class CatalogueItem(_Model):
    item_no: str
    item_type: str  # ART (single item) or SPR (set)
    name: str | None
    type: str | None
    measure: str | None
    design: str | None
    price_gbp: float | None
    previous_price_gbp: float | None
    category: str | None  # top-level category name
    rating: float | None
    rating_count: int | None
    url: str | None
    image: str | None
    in_range: bool | None  # sold at the snapshot's store
    quantity: int | None  # stock at the snapshot's store when it was taken
    stock_level: str | None
    locations: list[CatalogueLocation]
    packages: list[CataloguePackage]


class CatalogueStatus(_Model):
    loaded: bool
    snapshot_date: str | None = None
    fetched_at: str | None = None
    store: str | None = None
    products: int = 0
    # Item numbers the game content refers to that the loaded catalogue doesn't have.
    missing_items: list[str] = []


class StorageStatus(_Model):
    """Disk use on the data volume, for the operator (ADMIN_KEY only)."""

    total_bytes: int
    free_bytes: int
    # Below this, new games and photos are refused.
    min_free_bytes: int
    accepting_uploads: bool
    db_bytes: int
    photo_count: int
    photo_bytes: int
    games: int
