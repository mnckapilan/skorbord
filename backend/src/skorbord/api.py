"""HTTP API (mounted at /api)."""

import secrets
import sqlite3
import zlib
from collections.abc import AsyncIterator
from itertools import cycle, islice
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sse_starlette import EventSourceResponse, ServerSentEvent

from skorbord import clock as rounds
from skorbord import repo, scoring, views
from skorbord.auth import AdminGame, Operator, Player
from skorbord.catalogue import Catalogue, InvalidCatalogueError
from skorbord.deps import BrokerDep, CatalogueDep, CatalogueStoreDep, ContentDep, Db, Now
from skorbord.events import Broker
from skorbord.models import (
    AdminTeam,
    AdminView,
    CatalogueItem,
    CatalogueStatus,
    Clock,
    CreatedGame,
    CreateGameBody,
    CreateTeamBody,
    ExtendBody,
    GameView,
    JoinBody,
    JoinInfo,
    Leaderboard,
    Me,
    MySubmission,
    Session,
    SubmitBody,
    UpdateTeamBody,
)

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


# Challenge types teams can answer so far (the rest are visible stubs in the app).
PLAYABLE = ("quiz", "item")
# Upper bound for an uploaded catalogue file, after gzip decoding (a full snapshot is ~70 MB).
MAX_CATALOGUE_BYTES = 512 * 1024 * 1024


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
async def my_submissions(
    player: Player, conn: Db, content: ContentDep, catalogue: CatalogueDep
) -> list[MySubmission]:
    rows = repo.list_team_submissions(conn, player["game_id"], player["team_id"])
    return [views.my_submission(content, r, catalogue) for r in rows]


@router.post("/submissions", status_code=201)
async def submit(
    body: SubmitBody,
    player: Player,
    conn: Db,
    content: ContentDep,
    catalogue: CatalogueDep,
    broker: BrokerDep,
    now: Now,
) -> MySubmission:
    challenge = content.challenge(body.challenge_id)
    if challenge is None:
        raise _not_found("Challenge")
    game_id, team_id = player["game_id"], player["team_id"]
    clock = views.load_clock(conn, content, game_id, now)
    rnd = scoring.round_of(content, challenge.id)
    if clock.phase != "playing" or rnd is None or rnd.id != clock.round_id:
        raise _conflict("This challenge isn't open.")
    if challenge.type not in PLAYABLE:
        raise _conflict("This challenge type isn't playable yet.")
    if repo.get_team_submission(conn, game_id, team_id, challenge.id) is not None:
        raise _conflict("Your team already answered this.")
    row = repo.insert_submission(
        conn, game_id, player["id"], team_id, challenge.id, body.answer, now
    )
    broker.publish()
    return views.my_submission(content, row, catalogue)


@router.get("/games/{game_id}/leaderboard")
async def get_leaderboard(
    game_id: str, conn: Db, content: ContentDep, catalogue: CatalogueDep
) -> Leaderboard:
    if repo.get_game(conn, game_id) is None:
        raise _not_found("Game")
    return views.leaderboard(conn, content, game_id, catalogue)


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
    broker.publish()  # item-based answers may score differently now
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
