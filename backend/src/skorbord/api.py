"""HTTP API (mounted at /api)."""

import sqlite3
from collections.abc import AsyncIterator
from datetime import datetime
from itertools import cycle, islice
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from sse_starlette import EventSourceResponse, ServerSentEvent

from skorbord import clock as rounds
from skorbord import judging, photos, repo, scoring, views
from skorbord.auth import AdminGame, Player
from skorbord.deps import BrokerDep, ContentDep, Db, JudgeDep, Now, SettingsDep
from skorbord.events import Broker
from skorbord.models import (
    AdminTeam,
    AdminView,
    Clock,
    CreatedGame,
    CreateGameBody,
    CreateTeamBody,
    ExtendBody,
    Gallery,
    GameView,
    JoinBody,
    JoinInfo,
    JudgedAnswer,
    Leaderboard,
    Me,
    MySubmission,
    ReviewBody,
    Session,
    SubmitBody,
    UpdateTeamBody,
)
from skorbord.schema import Challenge, Content, takes_photo

router = APIRouter(prefix="/api")

# Neobrutalism-friendly team colours, cycled by team count.
PALETTE = (
    "#ff6b6b",
    "#4dabf7",
    "#69db7c",
    "#ffd43b",
    "#da77f2",
    "#ff922b",
    "#38d9a9",
    "#f783ac",
)


class Health(BaseModel):
    status: str = "ok"


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found.")


@router.get("/health")
async def health() -> Health:
    return Health()


@router.get("/events", response_class=EventSourceResponse, response_model=None)
async def events(request: Request) -> EventSourceResponse:
    broker: Broker = request.app.state.broker

    async def stream() -> AsyncIterator[ServerSentEvent]:
        queue = broker.subscribe()
        try:
            yield ServerSentEvent(event="hello", data="ok")
            while True:
                await queue.get()
                yield ServerSentEvent(event="changed", data="changed")
        finally:
            broker.unsubscribe(queue)

    return EventSourceResponse(stream(), ping=15)


# --- public ------------------------------------------------------------------


@router.post("/games", status_code=201)
async def create_game(
    body: CreateGameBody, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> CreatedGame:
    game_id, admin_token = repo.create_game(conn, body.title or content.title, now)
    broker.publish()
    return CreatedGame(game_id=game_id, admin_token=admin_token)


@router.get("/games/{game_id}")
async def get_game(game_id: str, conn: Db, content: ContentDep, now: Now) -> GameView:
    game = repo.get_game(conn, game_id)
    if game is None:
        raise _not_found("Game")
    return views.game_view(conn, content, game, now)


@router.get("/join/{invite_code}")
async def join_info(invite_code: str, conn: Db, content: ContentDep, now: Now) -> JoinInfo:
    team = repo.get_team_by_invite(conn, invite_code)
    if team is None:
        raise _not_found("Invite link")
    game = repo.get_game(conn, team["game_id"])
    assert game is not None
    return JoinInfo(
        game_id=game["id"],
        game_title=game["title"],
        team=views.team_summary(team),
        phase=views.load_clock(conn, content, game["id"], now).phase,
    )


@router.post("/join/{invite_code}", status_code=201)
async def join(
    invite_code: str,
    body: JoinBody,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
    now: Now,
) -> Session:
    team = repo.get_team_by_invite(conn, invite_code)
    if team is None:
        raise _not_found("Invite link")
    game_id = team["game_id"]
    if views.load_clock(conn, content, game_id, now).phase == "finished":
        raise _conflict("This game is already over.")
    if repo.player_name_taken(conn, game_id, body.name):
        raise _conflict("That name is already taken in this game. Pick another.")
    player = repo.insert_player(conn, game_id, team["id"], body.name, now)
    broker.publish()
    return Session(
        token=player["token"], player_id=player["id"], game_id=game_id, team_id=team["id"]
    )


@router.get("/me")
async def me(player: Player) -> Me:
    return Me(
        player_id=player["id"],
        name=player["name"],
        game_id=player["game_id"],
        team_id=player["team_id"],
    )


@router.get("/me/submissions")
async def my_submissions(player: Player, conn: Db, content: ContentDep) -> list[MySubmission]:
    rows = repo.list_team_submissions(conn, player["game_id"], player["team_id"])
    return [views.my_submission(conn, content, r) for r in scoring.latest_only(rows)]


def _open_challenge(
    conn: sqlite3.Connection,
    content: Content,
    player: sqlite3.Row,
    challenge_id: str,
    now: datetime,
) -> Challenge:
    """The challenge, if it's in the running round and the player's team may answer it (no
    answer yet, or a photo the host rejected)."""
    challenge = content.challenge(challenge_id)
    if challenge is None:
        raise _not_found("Challenge")
    clock = views.load_clock(conn, content, player["game_id"], now)
    rnd = scoring.round_of(content, challenge.id)
    if clock.phase != "playing" or rnd is None or rnd.id != clock.round_id:
        raise _conflict("This challenge isn't open.")
    latest = repo.get_team_submission(conn, player["game_id"], player["team_id"], challenge.id)
    if latest is not None and not scoring.can_retry(
        challenge, latest, repo.get_judgement(conn, latest["id"])
    ):
        raise _conflict("Your team already answered this.")
    return challenge


@router.post("/submissions", status_code=201)
async def submit(
    body: SubmitBody,
    player: Player,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
    judge: JudgeDep,
    settings: SettingsDep,
    now: Now,
    background: BackgroundTasks,
) -> MySubmission:
    challenge = _open_challenge(conn, content, player, body.challenge_id, now)
    if takes_photo(challenge):
        raise _conflict("This challenge takes a photo.")
    if challenge.type != "quiz":
        raise _conflict("This challenge type isn't playable yet.")
    row = repo.insert_submission(
        conn, player["game_id"], player["id"], player["team_id"], challenge.id, body.answer, now
    )
    if scoring.needs_model(challenge, row):
        background.add_task(
            judging.judge_submission,
            conn,
            judge,
            broker,
            content,
            settings.photos_dir,
            row["id"],
            now,
        )
    broker.publish()
    return views.my_submission(conn, content, row)


@router.post("/submissions/photo", status_code=201)
async def submit_photo(
    challenge_id: Annotated[str, Form()],
    photo: UploadFile,
    player: Player,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
    judge: JudgeDep,
    settings: SettingsDep,
    now: Now,
    background: BackgroundTasks,
) -> MySubmission:
    """Upload a photo answer (multipart). `now` is when the request arrived, so an upload that
    started before the deadline still counts."""
    data = await photo.read(photos.MAX_BYTES + 1)
    if len(data) > photos.MAX_BYTES:
        raise HTTPException(status_code=413, detail="That photo is too big.")
    ext = photos.image_extension(data)
    if ext is None:
        raise HTTPException(status_code=415, detail="That doesn't look like a photo.")
    # No awaits from here on: the checks and the insert can't interleave with another upload.
    challenge = _open_challenge(conn, content, player, challenge_id, now)
    if not takes_photo(challenge):
        raise _conflict("This challenge doesn't take a photo.")
    name = photos.save(settings.photos_dir, data, ext)
    row = repo.insert_submission(
        conn, player["game_id"], player["id"], player["team_id"], challenge.id, None, now, name
    )
    if scoring.needs_model(challenge, row):
        background.add_task(
            judging.judge_submission,
            conn,
            judge,
            broker,
            content,
            settings.photos_dir,
            row["id"],
            now,
        )
    broker.publish()
    return views.my_submission(conn, content, row)


@router.get("/games/{game_id}/gallery")
async def get_gallery(game_id: str, conn: Db, content: ContentDep, now: Now) -> Gallery:
    """Everyone's photos, but only once the game is over (nobody sees other teams' before)."""
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    if views.load_clock(conn, content, game_id, now).phase != "finished":
        raise HTTPException(status_code=403, detail="The gallery opens when the game is over.")
    return views.gallery(conn, content, game_id)


@router.get("/games/{game_id}/leaderboard")
async def get_leaderboard(game_id: str, conn: Db, content: ContentDep) -> Leaderboard:
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    return views.leaderboard(conn, content, game_id)


# --- admin: view and teams ---------------------------------------------------


@router.get("/games/{game_id}/admin")
async def admin_view(game: AdminGame, conn: Db) -> AdminView:
    return AdminView(teams=views.admin_teams(conn, game["id"]))


def _team_or_404(conn: sqlite3.Connection, game_id: str, team_id: str) -> sqlite3.Row:
    team = repo.get_team(conn, game_id, team_id)
    if team is None:
        raise _not_found("Team")
    return team


def _check_team_name(
    conn: sqlite3.Connection, game_id: str, name: str, except_team_id: str | None = None
) -> None:
    if repo.team_name_taken(conn, game_id, name, except_team_id):
        raise _conflict("Another team already has that name.")


@router.post("/games/{game_id}/teams", status_code=201)
async def create_team(
    body: CreateTeamBody, game: AdminGame, conn: Db, broker: BrokerDep, now: Now
) -> AdminTeam:
    _check_team_name(conn, game["id"], body.name)
    color = body.color or next(islice(cycle(PALETTE), len(repo.list_teams(conn, game["id"])), None))
    team = repo.insert_team(conn, game["id"], body.name, color, now)
    broker.publish()
    return views.admin_team(conn, team)


@router.patch("/games/{game_id}/teams/{team_id}")
async def update_team(
    team_id: str, body: UpdateTeamBody, game: AdminGame, conn: Db, broker: BrokerDep
) -> AdminTeam:
    team = _team_or_404(conn, game["id"], team_id)
    name = body.name or team["name"]
    _check_team_name(conn, game["id"], name, team_id)
    repo.update_team(conn, team_id, name, body.color or team["color"])
    broker.publish()
    return views.admin_team(conn, _team_or_404(conn, game["id"], team_id))


@router.delete("/games/{game_id}/teams/{team_id}", status_code=204)
async def delete_team(team_id: str, game: AdminGame, conn: Db, broker: BrokerDep) -> Response:
    _team_or_404(conn, game["id"], team_id)
    if repo.count_team_players(conn, team_id):
        raise _conflict("Remove the team's players first.")
    repo.delete_team(conn, team_id)
    broker.publish()
    return Response(status_code=204)


@router.post("/games/{game_id}/teams/{team_id}/rotate-invite")
async def rotate_invite(team_id: str, game: AdminGame, conn: Db, broker: BrokerDep) -> AdminTeam:
    _team_or_404(conn, game["id"], team_id)
    repo.rotate_invite(conn, team_id)
    broker.publish()
    return views.admin_team(conn, _team_or_404(conn, game["id"], team_id))


@router.delete("/games/{game_id}/players/{player_id}", status_code=204)
async def kick_player(player_id: str, game: AdminGame, conn: Db, broker: BrokerDep) -> Response:
    if repo.get_player(conn, game["id"], player_id) is None:
        raise _not_found("Player")
    if repo.count_player_submissions(conn, player_id):
        raise _conflict("This player already has submissions and cannot be removed.")
    repo.delete_player(conn, player_id)
    broker.publish()
    return Response(status_code=204)


# --- admin: judging ------------------------------------------------------------


@router.get("/games/{game_id}/judging")
async def judging_log(game: AdminGame, conn: Db, content: ContentDep) -> list[JudgedAnswer]:
    return views.judging_log(conn, content, game["id"])


_REVIEW_STATUS = {"approved": "approved", "rejected": "rejected", "clear": "pending"}


@router.post("/games/{game_id}/submissions/{submission_id}/review")
async def review_submission(
    submission_id: str,
    body: ReviewBody,
    game: AdminGame,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
) -> JudgedAnswer:
    row = repo.get_submission(conn, game["id"], submission_id)
    entry = views.judged_answer(content, row, None) if row is not None else None
    if row is None or entry is None:
        raise _not_found("Submission")
    repo.set_submission_status(conn, submission_id, _REVIEW_STATUS[body.decision])
    broker.publish()
    updated = repo.get_submission(conn, game["id"], submission_id)
    assert updated is not None
    result = views.judged_answer(content, updated, repo.get_judgement(conn, submission_id))
    assert result is not None
    return result


# --- admin: round clock ------------------------------------------------------


@router.post("/games/{game_id}/rounds/next")
async def start_next_round(
    game: AdminGame, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> Clock:
    game_id = game["id"]
    clock = views.load_clock(conn, content, game_id, now)
    if clock.phase not in ("lobby", "break"):
        raise _conflict("A round is already running or the game is over.")
    if not repo.list_teams(conn, game_id):
        raise _conflict("Create at least one team before starting.")
    if clock.next_round_id is None:
        raise _conflict("This game has no rounds.")
    repo.set_state(conn, game_id, rounds.started_key(clock.next_round_id), rounds.to_iso(now))
    broker.publish()
    return views.load_clock(conn, content, game_id, now)


def _require_playing(clock: Clock) -> str:
    if clock.phase != "playing" or clock.round_id is None:
        raise _conflict("No round is running.")
    return clock.round_id


@router.post("/games/{game_id}/rounds/end")
async def end_round(
    game: AdminGame, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> Clock:
    round_id = _require_playing(views.load_clock(conn, content, game["id"], now))
    repo.set_state(conn, game["id"], rounds.ended_key(round_id), rounds.to_iso(now))
    broker.publish()
    return views.load_clock(conn, content, game["id"], now)


@router.post("/games/{game_id}/rounds/extend")
async def extend_round(
    body: ExtendBody, game: AdminGame, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> Clock:
    game_id = game["id"]
    round_id = _require_playing(views.load_clock(conn, content, game_id, now))
    key = rounds.extra_key(round_id)
    extra = int(repo.get_state(conn, game_id).get(key, "0")) + body.minutes
    repo.set_state(conn, game_id, key, str(extra))
    broker.publish()
    return views.load_clock(conn, content, game_id, now)
