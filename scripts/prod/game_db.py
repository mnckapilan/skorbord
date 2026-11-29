"""Runs inside the production container (sent by wipe-game-db.sh over `railway ssh`).

`list`: what the game DB holds, read-only. `wipe`: delete every game and everything that
happened in it, plus the photos. The IKEA catalogue (/data/catalogue) is never touched.
"""

import sqlite3
import sys
from pathlib import Path

DB = "/data/skorbord.db"
PHOTOS = Path("/data/photos")
# Children before parents, so foreign keys hold at every step.
TABLES = (
    "judgements",
    "submission_photos",
    "hints",
    "adjustments",
    "submissions",
    "game_state",
    "players",
    "teams",
    "games",
)


def show(c: sqlite3.Connection) -> None:
    count = lambda t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: E731
    counts = ", ".join(f"{t} {count(t)}" for t in TABLES)
    print(f"{counts}, photos {sum(1 for p in PHOTOS.iterdir() if p.is_file())}")
    for game_id, title, created in c.execute("SELECT id, title, created_at FROM games"):
        print(f"  {game_id}  {created[:16]}  {title}")


def main(action: str) -> None:
    if action == "list":
        show(sqlite3.connect(f"file:{DB}?mode=ro", uri=True))
        return
    assert action == "wipe", action
    c = sqlite3.connect(DB, isolation_level=None)
    c.execute("PRAGMA foreign_keys = ON")
    c.execute("BEGIN")
    for t in TABLES:
        c.execute(f"DELETE FROM {t}")
    c.execute("COMMIT")
    c.execute("VACUUM")
    for p in PHOTOS.iterdir():
        if p.is_file():
            p.unlink()
    print("Wiped. Now:")
    show(c)


main(sys.argv[1])
