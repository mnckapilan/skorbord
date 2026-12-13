"""HTTP API (mounted at /api)."""

import secrets
import sqlite3
import zlib
from collections import Counter
from collections.abc import AsyncIterator
from datetime import datetime
from itertools import cycle, islice
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel
from sse_starlette import EventSourceResponse, ServerSentEvent

from skorbord import clock as rounds
from skorbord import judging, photos, repo, scoring, storage, views
from skorbord.auth import AdminGame, Operator, Player, TeamPlayer
from skorbord.catalogue import Catalogue, CatalogueStore, InvalidCatalogueError
from skorbord.deps import (
    BrokerDep,
    BudgetDep,
    CatalogueDep,
    CatalogueStoreDep,
    ContentDep,
    Db,
    JudgeDep,
    Now,
    SettingsDep,
)
from skorbord.events import Broker
from skorbord.guard import Budget
from skorbord.judge import Judge
from skorbord.limits import (
    CREATE_GAME,
    JOIN,
    JOIN_MISS,
    ClientIp,
    Limiter,
    LimiterDep,
    PlayerSend,
    per_ip,
)
from skorbord.models import (
    AdjustBody,
    Adjustment,
    AdminTeam,
    AdminView,
    CatalogueItem,
    CatalogueStatus,
    Clock,
    CreatedGame,
    CreateGameBody,
    CreateTeamBody,
    ExtendBody,
    Feed,
    Gallery,
    GameView,
    HintBody,
    JoinBody,
    JoinInfo,
    JudgedAnswer,
    Leaderboard,
    Me,
    MovePlayerBody,
    MySubmission,
    NewTeamBody,
    PickTeamBody,
    Recap,
    RequestId,
    ReviewBody,
    Session,
    StorageStatus,
    SubmitBody,
    TakenHint,
    UpdateTeamBody,
)
from skorbord.schema import MAX_PHOTOS, Challenge, Content, GuessChallenge, takes_photo
from skorbord.settings import Settings

router = APIRouter(prefix="/api")

# Neobrutalism-friendly team colours, cycled by team count. No blue or yellow: those are the
# app's own colours (blue chrome, yellow for your team and actions).
PALETTE = (
    "#ff6b6b",
    "#69db7c",
    "#da77f2",
    "#ff922b",
    "#38d9a9",
    "#f783ac",
)


# Challenge types teams answer by typing (photos go through /submissions/photo).
PLAYABLE_TEXT = ("quiz", "item", "guess")
# Upper bound for an uploaded catalogue file, after gzip decoding (a full snapshot is ~60 MB).
MAX_CATALOGUE_BYTES = 512 * 1024 * 1024
MAX_PHOTOS_PER_UPLOAD = MAX_PHOTOS


class Health(BaseModel):
    status: str = "ok"


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found.")


@router.get("/health")
async def health() -> Health:
    return Health()


@router.get("/storage", dependencies=[Operator])
async def storage_status(conn: Db, settings: SettingsDep) -> StorageStatus:
    """Disk use on the data volume. Needs the server's ADMIN_KEY."""
    usage = storage.disk_usage(settings.data_dir)
    files = [p.stat().st_size for p in settings.photos_dir.iterdir() if p.is_file()]
    db_files = (settings.db_path.with_name(settings.db_path.name + end) for end in ("", "-wal"))
    return StorageStatus(
        total_bytes=usage.total,
        free_bytes=usage.free,
        min_free_bytes=settings.min_free_bytes,
        accepting_uploads=usage.free >= settings.min_free_bytes,
        db_bytes=sum(p.stat().st_size for p in db_files if p.is_file()),
        photo_count=len(files),
        photo_bytes=sum(files),
        games=repo.count_games(conn),
    )


def _ping() -> ServerSentEvent:
    """A named keepalive: SSE comments never reach JavaScript, and the client watchdog needs it."""
    return ServerSentEvent(event="ping", data="ping")


@router.get("/events", response_class=EventSourceResponse, response_model=None)
async def events(request: Request, ip: ClientIp, limiter: LimiterDep) -> EventSourceResponse:
    broker: Broker = request.app.state.broker
    if not limiter.open_stream(ip):
        # The web app retries with backoff, like after any dropped connection.
        raise HTTPException(
            status_code=429, detail="Too many live connections.", headers={"Retry-After": "30"}
        )

    async def stream() -> AsyncIterator[ServerSentEvent]:
        queue = broker.subscribe()
        try:
            yield ServerSentEvent(event="hello", data="ok")
            while True:
                await queue.get()
                yield ServerSentEvent(event="changed", data="changed")
        finally:
            broker.unsubscribe(queue)
            limiter.close_stream(ip)

    return EventSourceResponse(stream(), ping=15, ping_message_factory=_ping)


# --- public ------------------------------------------------------------------


@router.post("/games", status_code=201, dependencies=[Depends(per_ip(CREATE_GAME))])
async def create_game(
    body: CreateGameBody, conn: Db, settings: SettingsDep, broker: BrokerDep, now: Now
) -> CreatedGame:
    storage.require_free_space(settings)
    game_id, admin_token = repo.create_game(conn, body.title, now)
    broker.publish()
    return CreatedGame(game_id=game_id, admin_token=admin_token)


@router.get("/games/{game_id}")
async def get_game(game_id: str, conn: Db, content: ContentDep, now: Now) -> GameView:
    game = repo.get_game(conn, game_id)
    if game is None:
        raise _not_found("Game")
    return views.game_view(conn, content, game, now)


def _game_by_code(
    conn: sqlite3.Connection, limiter: Limiter, ip: str, join_code: str
) -> sqlite3.Row:
    """The game with this join code. Wrong codes count against the IP, so codes can't be
    guessed one after another."""
    limiter.check(JOIN_MISS, ip)
    game = repo.get_game_by_code(conn, join_code)
    if game is None:
        limiter.take(JOIN_MISS, ip)
        raise _not_found("Game")
    return game


@router.get("/join/{join_code}")
async def join_info(
    join_code: str, conn: Db, content: ContentDep, now: Now, limiter: LimiterDep, ip: ClientIp
) -> JoinInfo:
    game = _game_by_code(conn, limiter, ip, join_code)
    return JoinInfo(
        game_id=game["id"],
        game_title=game["title"],
        phase=views.load_clock(conn, content, game["id"], now).phase,
    )


@router.post("/join/{join_code}", status_code=201, dependencies=[Depends(per_ip(JOIN))])
async def join(
    join_code: str,
    body: JoinBody,
    conn: Db,
    content: ContentDep,
    settings: SettingsDep,
    broker: BrokerDep,
    now: Now,
    limiter: LimiterDep,
    ip: ClientIp,
) -> Session:
    """Join the game with a name; you pick or start a team next."""
    game_id = _game_by_code(conn, limiter, ip, join_code)["id"]
    if body.request_id is not None:
        # The same phone sending the same join again (its reply got lost): same player.
        earlier = repo.get_player_by_request(conn, game_id, body.request_id)
        if earlier is not None:
            return _session(earlier)
    if views.load_clock(conn, content, game_id, now).phase == "finished":
        raise _conflict("This game is already over.")
    if repo.player_name_taken(conn, game_id, body.name):
        raise _conflict("That name is already taken in this game. Pick another.")
    storage.require_room_for_player(conn, settings, game_id)
    player = repo.insert_player(conn, game_id, None, body.name, now, body.request_id)
    broker.publish()
    return _session(player)


def _session(player: sqlite3.Row) -> Session:
    return Session(
        token=player["token"],
        player_id=player["id"],
        game_id=player["game_id"],
        team_id=player["team_id"],
    )


def _team_lock(
    conn: sqlite3.Connection, content: Content, player: sqlite3.Row, now: datetime
) -> str | None:
    """Why the player can't pick or start a team now, or None if they can. Teams are free
    outside rounds; during one, only a player still without a team may pick one, so answers
    and points stay with the team that was playing."""
    phase = views.load_clock(conn, content, player["game_id"], now).phase
    if phase == "finished":
        return "The game is over."
    if phase == "playing" and player["team_id"] is not None:
        return "Teams are locked while a round is on. Switch in the break."
    return None


def _me(conn: sqlite3.Connection, content: Content, player: sqlite3.Row, now: datetime) -> Me:
    game = repo.get_game(conn, player["game_id"])
    assert game is not None
    return Me(
        player_id=player["id"],
        name=player["name"],
        game_id=player["game_id"],
        team_id=player["team_id"],
        join_code=game["join_code"],
        can_change_team=_team_lock(conn, content, player, now) is None,
    )


@router.get("/me")
async def me(player: Player, conn: Db, content: ContentDep, now: Now) -> Me:
    return _me(conn, content, player, now)


def _move(conn: sqlite3.Connection, player: sqlite3.Row, team_id: str) -> None:
    """Put the player in a team; the team they left goes if it's now empty and unused."""
    repo.set_player_team(conn, player["id"], team_id)
    left = player["team_id"]
    if left is not None and left != team_id and repo.team_is_unused(conn, left):
        repo.delete_team(conn, left)


@router.put("/me/team", dependencies=[PlayerSend])
async def pick_team(
    body: PickTeamBody, player: Player, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> Me:
    """Join a team in your game, or switch to it."""
    team = _team_or_404(conn, player["game_id"], body.team_id)
    if player["team_id"] != team["id"]:  # picking your own team again changes nothing
        if (reason := _team_lock(conn, content, player, now)) is not None:
            raise _conflict(reason)
        _move(conn, player, team["id"])
        broker.publish()
    return _me(conn, content, _reload(conn, player), now)


@router.post("/me/team", status_code=201, dependencies=[PlayerSend])
async def start_team(
    body: NewTeamBody,
    player: Player,
    conn: Db,
    content: ContentDep,
    settings: SettingsDep,
    broker: BrokerDep,
    now: Now,
) -> Me:
    """Start a team and join it. Resending after a lost reply finds you already in it."""
    game_id = player["game_id"]
    current = player["team_id"] and repo.get_team(conn, game_id, player["team_id"])
    if current and current["name"].casefold() == body.name.casefold():
        return _me(conn, content, player, now)
    if (reason := _team_lock(conn, content, player, now)) is not None:
        raise _conflict(reason)
    _check_team_name(conn, game_id, body.name)
    storage.require_room_for_team(conn, settings, game_id)
    team = repo.insert_team(conn, game_id, body.name, _next_colour(conn, game_id), now)
    _move(conn, player, team["id"])
    broker.publish()
    return _me(conn, content, _reload(conn, player), now)


def _reload(conn: sqlite3.Connection, player: sqlite3.Row) -> sqlite3.Row:
    row = repo.get_player(conn, player["game_id"], player["id"])
    assert row is not None
    return row


def _next_colour(conn: sqlite3.Connection, game_id: str) -> str:
    """The first palette colour no team has, else the next one round the cycle."""
    teams = repo.list_teams(conn, game_id)
    used = {t["color"] for t in teams}
    free = [c for c in PALETTE if c not in used]
    return free[0] if free else next(islice(cycle(PALETTE), len(teams), None))


@router.get("/me/submissions")
async def my_submissions(
    player: Player, conn: Db, content: ContentDep, catalogue: CatalogueDep, now: Now
) -> list[MySubmission]:
    """Your team's latest answer per challenge (earlier attempts stay stored)."""
    if player["team_id"] is None:
        return []
    rows = repo.list_team_submissions(conn, player["game_id"], player["team_id"])
    scores = views.game_scores(conn, content, player["game_id"])
    clock = views.load_clock(conn, content, player["game_id"], now)
    attempts = Counter(r["challenge_id"] for r in rows)
    return [
        views.my_submission(conn, content, r, catalogue, clock, scores, attempts[r["challenge_id"]])
        for r in scoring.latest_only(rows)
    ]


def _open_challenge(
    conn: sqlite3.Connection,
    content: Content,
    player: sqlite3.Row,
    challenge_id: str,
    now: datetime,
) -> Challenge:
    """The challenge, if it's in the running round and the player's team may answer it (no
    answer yet, or one it may change)."""
    challenge = content.challenge(challenge_id)
    if challenge is None:
        raise _not_found("Challenge")
    clock = views.load_clock(conn, content, player["game_id"], now)
    rnd = scoring.round_of(content, challenge.id)
    if clock.phase != "playing" or rnd is None or rnd.id != clock.round_id:
        raise _conflict("This challenge isn't open.")
    latest = repo.get_team_submission(conn, player["game_id"], player["team_id"], challenge.id)
    if latest is not None and not scoring.can_change(
        challenge, latest, repo.get_judgement(conn, latest["id"])
    ):
        judgement = repo.get_judgement(conn, latest["id"])
        raise _conflict(_locked_reason(conn, player, challenge, latest, judgement))
    return challenge


def _locked_reason(
    conn: sqlite3.Connection,
    player: sqlite3.Row,
    challenge: Challenge,
    latest: sqlite3.Row,
    judgement: sqlite3.Row | None,
) -> str:
    if scoring.decide(challenge, latest, judgement)[0] == "checking":
        if latest["player_id"] == player["id"]:
            return "Your last answer is still being checked. Try again in a moment."
        sender = repo.get_player(conn, player["game_id"], latest["player_id"])
        who = sender["name"] if sender is not None else "A teammate"
        return f"{who} just sent an answer and it's being checked. Have a look in a moment."
    return "Your team's answer is locked."


def _start_judging(
    conn: sqlite3.Connection,
    content: Content,
    judge: Judge,
    budget: Budget,
    broker: Broker,
    settings: Settings,
    catalogues: CatalogueStore,
    background: BackgroundTasks,
    row: sqlite3.Row,
    now: datetime,
) -> None:
    """Catalogue checks are recorded now; anything the model must judge runs after the
    response."""
    if judging.judge_now(conn, content, catalogues.current, row["id"], now):
        return
    background.add_task(
        judging.judge_submission,
        conn,
        judge,
        broker,
        content,
        settings.photos_dir,
        catalogues,
        budget,
        row["id"],
        now,
    )


@router.post("/submissions", status_code=201, dependencies=[PlayerSend])
async def submit(
    body: SubmitBody,
    player: TeamPlayer,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
    judge: JudgeDep,
    budget: BudgetDep,
    settings: SettingsDep,
    catalogues: CatalogueStoreDep,
    now: Now,
    background: BackgroundTasks,
) -> MySubmission:
    earlier = repo.get_submission_by_request(conn, player["id"], body.request_id)
    if earlier is not None:  # a resend after a lost reply: it's already stored
        return _sent(conn, content, catalogues, earlier, now)
    challenge = _open_challenge(conn, content, player, body.challenge_id, now)
    if takes_photo(challenge):
        raise _conflict("This challenge takes a photo.")
    if challenge.type not in PLAYABLE_TEXT:
        raise _conflict("This challenge type isn't playable yet.")
    if isinstance(challenge, GuessChallenge) and scoring.first_number(body.answer) is None:
        raise HTTPException(status_code=422, detail="Enter a number.")
    storage.require_room_for_answer(conn, settings, player["game_id"])
    row = repo.insert_submission(
        conn,
        player["game_id"],
        player["id"],
        player["team_id"],
        challenge.id,
        body.answer,
        now,
        request_id=body.request_id,
    )
    _start_judging(conn, content, judge, budget, broker, settings, catalogues, background, row, now)
    broker.publish()
    return _sent(conn, content, catalogues, row, now)


def _sent(
    conn: sqlite3.Connection,
    content: Content,
    catalogues: CatalogueStore,
    row: sqlite3.Row,
    now: datetime,
) -> MySubmission:
    clock = views.load_clock(conn, content, row["game_id"], now)
    return views.my_submission(conn, content, row, catalogues.current, clock)


@router.post("/submissions/photo", status_code=201, dependencies=[PlayerSend])
async def submit_photo(
    challenge_id: Annotated[str, Form()],
    photo: list[UploadFile],
    player: TeamPlayer,
    conn: Db,
    content: ContentDep,
    broker: BrokerDep,
    judge: JudgeDep,
    budget: BudgetDep,
    settings: SettingsDep,
    catalogues: CatalogueStoreDep,
    now: Now,
    background: BackgroundTasks,
    request_id: Annotated[RequestId | None, Form()] = None,
) -> MySubmission:
    """Upload a photo answer (multipart, one `photo` part per photo the challenge asks for, in
    order). `now` is when the request arrived, so an upload that started before the deadline
    still counts."""
    if len(photo) > MAX_PHOTOS_PER_UPLOAD:
        raise HTTPException(status_code=413, detail="Too many photos.")
    files: list[tuple[bytes, str]] = []
    for upload in photo:
        data = await upload.read(photos.MAX_BYTES + 1)
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(status_code=413, detail="That photo is too big.")
        ext = photos.image_extension(data)
        if ext is None:
            raise HTTPException(status_code=415, detail="That doesn't look like a photo.")
        files.append((data, ext))
    # No awaits from here on: the checks and the insert can't interleave with another upload.
    earlier = repo.get_submission_by_request(conn, player["id"], request_id)
    if earlier is not None:  # a resend after a lost reply: it's already stored
        return _sent(conn, content, catalogues, earlier, now)
    challenge = _open_challenge(conn, content, player, challenge_id, now)
    if not takes_photo(challenge):
        raise _conflict("This challenge doesn't take a photo.")
    if len(files) != challenge.photo_count:
        raise HTTPException(
            status_code=422, detail=f"This challenge takes {challenge.photo_count} photos."
        )
    storage.require_room_for_answer(conn, settings, player["game_id"])
    incoming = sum(len(data) for data, _ in files)
    storage.require_room_for_photos(conn, settings, player["game_id"], incoming)
    names = [photos.save(settings.photos_dir, data, ext) for data, ext in files]
    row = repo.insert_submission(
        conn,
        player["game_id"],
        player["id"],
        player["team_id"],
        challenge.id,
        None,
        now,
        names[0],
        names[1:],
        request_id,
    )
    _start_judging(conn, content, judge, budget, broker, settings, catalogues, background, row, now)
    broker.publish()
    return _sent(conn, content, catalogues, row, now)


@router.get("/me/hints")
async def my_hints(player: Player, conn: Db, content: ContentDep) -> list[TakenHint]:
    if player["team_id"] is None:
        return []
    return views.taken_hints(conn, content, player["game_id"], player["team_id"])


@router.post("/hints", status_code=201, dependencies=[PlayerSend])
async def take_hint(
    body: HintBody, player: TeamPlayer, conn: Db, content: ContentDep, broker: BrokerDep, now: Now
) -> TakenHint:
    """Reveal a challenge's hint to the player's team, for `hint_cost` points (once: asking
    again returns the same hint). Only while the challenge's round is running."""
    challenge = content.challenge(body.challenge_id)
    if challenge is None or challenge.hint is None:
        raise _not_found("Hint")
    clock = views.load_clock(conn, content, player["game_id"], now)
    rnd = scoring.round_of(content, challenge.id)
    if clock.phase != "playing" or rnd is None or rnd.id != clock.round_id:
        raise _conflict("This challenge isn't open.")
    repo.insert_hint(conn, player["game_id"], player["team_id"], challenge.id, player["id"], now)
    broker.publish()
    taken = views.taken_hints(conn, content, player["game_id"], player["team_id"])
    return next(h for h in taken if h.challenge_id == challenge.id)


@router.get("/games/{game_id}/gallery")
async def get_gallery(game_id: str, conn: Db, content: ContentDep, now: Now) -> Gallery:
    """Everyone's photos, but only once the game is over (nobody sees other teams' before)."""
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    if views.load_clock(conn, content, game_id, now).phase != "finished":
        raise HTTPException(status_code=403, detail="The gallery opens when the game is over.")
    return views.gallery(conn, content, game_id)


@router.get("/games/{game_id}/recap")
async def get_recap(
    game_id: str, conn: Db, content: ContentDep, catalogue: CatalogueDep, now: Now
) -> Recap:
    """The answers and every team's entries, for the rounds that are over (photos once the
    game is). A round still running, or not started, is never in it."""
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    clock = views.load_clock(conn, content, game_id, now)
    return views.recap(conn, content, game_id, clock, catalogue)


@router.get("/games/{game_id}/leaderboard")
async def get_leaderboard(game_id: str, conn: Db, content: ContentDep, now: Now) -> Leaderboard:
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    return views.leaderboard(conn, content, game_id, now)


@router.get("/games/{game_id}/feed")
async def get_feed(game_id: str, conn: Db, content: ContentDep) -> Feed:
    """What everyone may see happen, newest first, for notifications: scores on challenges
    whose results show at once, places in races and hunts, host points. Nothing the board
    hides."""
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    return views.feed(conn, content, game_id)


# --- admin: view and teams ---------------------------------------------------


@router.get("/games/{game_id}/admin")
async def admin_view(game: AdminGame, conn: Db) -> AdminView:
    return views.admin_view(conn, game)


@router.delete("/games/{game_id}", status_code=204)
async def delete_game(
    game: AdminGame, conn: Db, settings: SettingsDep, broker: BrokerDep
) -> Response:
    """Delete the game for good: teams, players, answers, verdicts, hints, adjustments and
    photos. The game's host (or the ADMIN_KEY) only."""
    names = repo.delete_game(conn, game["id"])
    photos.delete(settings.photos_dir, names)
    broker.publish()
    return Response(status_code=204)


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
    body: CreateTeamBody,
    game: AdminGame,
    conn: Db,
    settings: SettingsDep,
    broker: BrokerDep,
    now: Now,
) -> AdminTeam:
    _check_team_name(conn, game["id"], body.name)
    storage.require_room_for_team(conn, settings, game["id"])
    color = body.color or _next_colour(conn, game["id"])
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
        raise _conflict("Move or remove the team's players first.")
    if repo.team_has_history(conn, team_id):
        raise _conflict("This team has answered, so it stays in the results.")
    repo.delete_team(conn, team_id)
    broker.publish()
    return Response(status_code=204)


@router.put("/games/{game_id}/players/{player_id}/team")
async def move_player(
    player_id: str, body: MovePlayerBody, game: AdminGame, conn: Db, broker: BrokerDep
) -> AdminView:
    """The host puts a player in a team, at any time (team locks are for players)."""
    player = repo.get_player(conn, game["id"], player_id)
    if player is None:
        raise _not_found("Player")
    _move(conn, player, _team_or_404(conn, game["id"], body.team_id)["id"])
    broker.publish()
    return views.admin_view(conn, game)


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
async def judging_log(
    game: AdminGame, conn: Db, content: ContentDep, catalogue: CatalogueDep
) -> list[JudgedAnswer]:
    return views.judging_log(conn, content, game["id"], catalogue)


_REVIEW_STATUS = {"approved": "approved", "rejected": "rejected", "clear": "pending"}


@router.post("/games/{game_id}/submissions/{submission_id}/review")
async def review_submission(
    submission_id: str,
    body: ReviewBody,
    game: AdminGame,
    conn: Db,
    content: ContentDep,
    catalogue: CatalogueDep,
    broker: BrokerDep,
) -> JudgedAnswer:
    row = repo.get_submission(conn, game["id"], submission_id)
    entry = views.judged_answer(content, row, None, None) if row is not None else None
    if row is None or entry is None:
        raise _not_found("Submission")
    repo.set_submission_status(conn, submission_id, _REVIEW_STATUS[body.decision])
    broker.publish()
    updated = repo.get_submission(conn, game["id"], submission_id)
    assert updated is not None
    judgement = repo.get_judgement(conn, submission_id)
    extra = repo.photo_paths(conn, updated)[1:]
    facts = views.game_facts(conn, game["id"])
    result = views.judged_answer(content, updated, judgement, catalogue, extra, facts)
    assert result is not None
    return result


# --- admin: point adjustments --------------------------------------------------


@router.get("/games/{game_id}/adjustments")
async def list_adjustments(game: AdminGame, conn: Db) -> list[Adjustment]:
    return views.adjustments(conn, game["id"])


@router.post("/games/{game_id}/adjustments", status_code=201)
async def add_adjustment(
    body: AdjustBody, game: AdminGame, conn: Db, broker: BrokerDep, now: Now
) -> Adjustment:
    """Give a team points (or take them, with negative points), any time, with a reason."""
    if body.points == 0:
        raise HTTPException(status_code=422, detail="Give or take at least 1 point.")
    _team_or_404(conn, game["id"], body.team_id)
    row = repo.insert_adjustment(conn, game["id"], body.team_id, body.points, body.reason, now)
    broker.publish()
    return views.adjustment(row)


@router.delete("/games/{game_id}/adjustments/{adjustment_id}", status_code=204)
async def delete_adjustment(
    adjustment_id: str, game: AdminGame, conn: Db, broker: BrokerDep
) -> Response:
    if not repo.delete_adjustment(conn, game["id"], adjustment_id):
        raise _not_found("Adjustment")
    broker.publish()
    return Response(status_code=204)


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


# --- IKEA catalogue ----------------------------------------------------------


@router.put("/catalogue", dependencies=[Operator])
async def upload_catalogue(
    request: Request, store: CatalogueStoreDep, content: ContentDep, broker: BrokerDep
) -> CatalogueStatus:
    """Replace the catalogue with the uploaded SQLite file (raw body, optionally gzipped).

    Needs the server's ADMIN_KEY: the catalogue is shared by every game.
    """
    gzipped = request.headers.get("content-encoding", "").lower() == "gzip"
    inflate = zlib.decompressobj(wbits=31) if gzipped else None
    tmp = store.path.with_name(f".upload-{secrets.token_hex(6)}.db")
    try:
        size = 0
        with tmp.open("wb") as f:
            async for chunk in request.stream():
                data = inflate.decompress(chunk) if inflate else chunk
                size += len(data)
                if size > MAX_CATALOGUE_BYTES:
                    raise HTTPException(status_code=413, detail="Catalogue file is too large.")
                f.write(data)
            if inflate:
                f.write(inflate.flush())
        catalogue = store.replace(tmp)
    except (InvalidCatalogueError, zlib.error) as e:
        raise HTTPException(status_code=400, detail=f"Not a catalogue file: {e}") from e
    finally:
        tmp.unlink(missing_ok=True)
    broker.publish()  # the host screen shows which snapshot is loaded
    return catalogue.status(content.item_refs())


@router.get("/games/{game_id}/catalogue")
async def catalogue_status(
    game: AdminGame, catalogue: CatalogueDep, content: ContentDep
) -> CatalogueStatus:
    refs = content.item_refs()
    if catalogue is None:
        return CatalogueStatus(loaded=False, missing_items=sorted(refs))
    return catalogue.status(refs)


def _require_catalogue(catalogue: Catalogue | None) -> Catalogue:
    if catalogue is None:
        raise _not_found("IKEA catalogue")
    return catalogue


@router.get("/games/{game_id}/catalogue/items")
async def catalogue_search(
    q: Annotated[str, Query(min_length=1, max_length=100)],
    game: AdminGame,
    catalogue: CatalogueDep,
) -> list[CatalogueItem]:
    """Item number (any format, e.g. 002.638.50) or words from the name, type or colour."""
    return _require_catalogue(catalogue).search(q)


@router.get("/games/{game_id}/catalogue/items/{item_no}")
async def catalogue_item(item_no: str, game: AdminGame, catalogue: CatalogueDep) -> CatalogueItem:
    item = _require_catalogue(catalogue).item(item_no)
    if item is None:
        raise _not_found("Item")
    return item
