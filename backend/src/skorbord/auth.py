"""Auth dependencies: player bearer token, per-game admin token or the global ADMIN_KEY.

The ones that read the DB are `async` so they run on the event loop with everything else that
uses the shared connection; a sync dependency would run in the thread pool (see
tests/test_db_threading.py).
"""

import secrets
import sqlite3
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from skorbord import repo
from skorbord.deps import Db, SettingsDep
from skorbord.limits import HOST, get_limiter


async def current_player(
    conn: Db, authorization: Annotated[str | None, Header()] = None
) -> sqlite3.Row:
    scheme, _, token = (authorization or "").partition(" ")
    player = repo.get_player_by_token(conn, token) if scheme.lower() == "bearer" else None
    if player is None:
        raise HTTPException(
            status_code=401,
            detail="You are not signed in. Join the game again with its code.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return player


async def current_team_player(
    player: Annotated[sqlite3.Row, Depends(current_player)],
) -> sqlite3.Row:
    """A signed-in player who is in a team (answers and hints belong to a team)."""
    if player["team_id"] is None:
        raise HTTPException(status_code=409, detail="Pick a team first.")
    return player


async def admin_game(
    game_id: str,
    request: Request,
    conn: Db,
    settings: SettingsDep,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> sqlite3.Row:
    """Resolve the game and require admin rights on it (404 unknown game, 403 bad token).
    Anyone can create a game, so a game's own host is rate limited on changes; the server's
    ADMIN_KEY isn't."""
    game = repo.get_game(conn, game_id)
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found.")
    given = (x_admin_token or "").encode()
    valid = (game["admin_token"], settings.admin_key.get_secret_value())
    # Evaluate both comparisons (no short-circuit) so timing does not reveal which matched.
    matches = [secrets.compare_digest(given, v.encode()) for v in valid]
    if not any(matches):
        raise HTTPException(status_code=403, detail="Admin access required.")
    if request.method != "GET" and not matches[1]:
        get_limiter(request).take(HOST, game_id)
    return game


def operator(settings: SettingsDep, x_admin_token: Annotated[str | None, Header()] = None) -> None:
    """Require the global ADMIN_KEY (per-game admin tokens are not enough)."""
    given = (x_admin_token or "").encode()
    if not secrets.compare_digest(given, settings.admin_key.get_secret_value().encode()):
        raise HTTPException(status_code=403, detail="The server's ADMIN_KEY is required.")


Player = Annotated[sqlite3.Row, Depends(current_player)]
TeamPlayer = Annotated[sqlite3.Row, Depends(current_team_player)]
AdminGame = Annotated[sqlite3.Row, Depends(admin_game)]
Operator = Depends(operator)
