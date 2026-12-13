"""Keeping the one disk from filling up: per-game limits, a free-space guard, and cleaning up
old games and stray photo files.

The game DB and the photos share one volume (rule 7). Anyone can create a game, so each game
has caps (settings.py), new games and photos stop when free space runs low, and games nobody
has touched for a while are deleted with their photos.
"""

import asyncio
import logging
import shutil
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import HTTPException

from skorbord import photos, repo
from skorbord.clock import ClockFn
from skorbord.events import Broker
from skorbord.settings import Settings

logger = logging.getLogger(__name__)

# A photo file no submission points at is only removed once it's this old, so an upload being
# saved right now is never touched.
ORPHAN_GRACE_SECONDS = 3600

# Tests replace this to fake a full disk.
disk_usage = shutil.disk_usage


def free_bytes(settings: Settings) -> int:
    return disk_usage(settings.data_dir).free


def require_free_space(settings: Settings, incoming: int = 0) -> None:
    """Refuse (507) if writing `incoming` more bytes would leave the disk too full."""
    if free_bytes(settings) - incoming < settings.min_free_bytes:
        raise HTTPException(
            status_code=507,
            detail="The server is running out of space, so it can't take this right now."
            " Tell the host.",
        )


def _full(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail)


def require_room_for_player(conn: sqlite3.Connection, settings: Settings, game_id: str) -> None:
    limit = settings.max_players_per_game
    if repo.count_in_game(conn, "players", game_id) >= limit:
        raise _full(f"This game is full: it already has {limit} players.")


def require_room_for_team(conn: sqlite3.Connection, settings: Settings, game_id: str) -> None:
    limit = settings.max_teams_per_game
    if repo.count_in_game(conn, "teams", game_id) >= limit:
        raise _full(f"This game already has {limit} teams, the most it can have. Join one.")


def require_room_for_answer(conn: sqlite3.Connection, settings: Settings, game_id: str) -> None:
    if repo.count_in_game(conn, "submissions", game_id) >= settings.max_submissions_per_game:
        raise _full("This game has taken all the answers it can. Tell the host.")


def game_photo_bytes(conn: sqlite3.Connection, photos_dir: Path, game_id: str) -> int:
    """How much disk the game's photos take."""
    paths = (photos.path_for(photos_dir, n) for n in repo.game_photo_names(conn, game_id))
    return sum(p.stat().st_size for p in paths if p is not None)


def require_room_for_photos(
    conn: sqlite3.Connection, settings: Settings, game_id: str, incoming: int
) -> None:
    """Refuse photos that would take the game past its share of the disk, or fill the disk."""
    used = game_photo_bytes(conn, settings.photos_dir, game_id)
    if used + incoming > settings.max_photo_bytes_per_game:
        raise _full("This game has no room for more photos. Tell the host.")
    require_free_space(settings, incoming)


# --- cleanup -------------------------------------------------------------------------------


def delete_idle_games(conn: sqlite3.Connection, photos_dir: Path, before: datetime) -> int:
    """Delete every game nothing has happened in since `before`, photos too. Returns how many."""
    game_ids = repo.idle_game_ids(conn, before)
    for game_id in game_ids:
        photos.delete(photos_dir, repo.delete_game(conn, game_id))
    return len(game_ids)


def delete_orphan_photos(conn: sqlite3.Connection, photos_dir: Path) -> int:
    """Delete photo files no submission points at (e.g. a request that failed after saving),
    once they're old enough not to be an upload in progress. Returns how many."""
    used = repo.all_photo_names(conn)
    cutoff = time.time() - ORPHAN_GRACE_SECONDS
    deleted = 0
    for path in photos_dir.iterdir():
        if path.name in used or photos.path_for(photos_dir, path.name) is None:
            continue  # in use, or not a photo we made
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            deleted += 1
    return deleted


def clean_up(conn: sqlite3.Connection, settings: Settings, broker: Broker, now: datetime) -> None:
    """Delete idle games and stray photos. Runs on the event loop (one shared connection)."""
    before = now - timedelta(days=settings.game_retention_days)
    games = delete_idle_games(conn, settings.photos_dir, before)
    orphans = delete_orphan_photos(conn, settings.photos_dir)
    if games or orphans:
        logger.info("cleanup: deleted %d idle games and %d stray photos", games, orphans)
    if games:
        broker.publish()
    logger.info("disk: %d MB free", free_bytes(settings) // (1024 * 1024))


def clean_up_safely(
    conn: sqlite3.Connection, settings: Settings, broker: Broker, now: datetime
) -> None:
    """`clean_up`, logging a failure instead of raising (it never stops the game)."""
    try:
        clean_up(conn, settings, broker, now)
    except Exception:
        logger.exception("cleanup failed")


async def clean_up_periodically(
    conn: sqlite3.Connection, settings: Settings, broker: Broker, clock: ClockFn
) -> None:
    """Run `clean_up` every `cleanup_interval_seconds` until cancelled."""
    while True:
        await asyncio.sleep(settings.cleanup_interval_seconds)
        clean_up_safely(conn, settings, broker, clock())
