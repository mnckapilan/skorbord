"""Guards in front of the LLM judge: what it may cost and what it gets to read.

Anyone can create a game and play it, and every model call is paid for with the server's
OpenRouter key. So calls are capped per game and per hour across all games, and answers that
look like instructions to the model never reach it. Whatever a guard stops goes to the host,
the same way as running without a key.
"""

import re
import sqlite3
from collections import deque
from datetime import datetime, timedelta

from skorbord import repo
from skorbord.clock import ClockFn

# The `model` of a verdict a guard gave instead of the model.
GUARD_MODEL = "guard"
# Real answers are a word, a name or a number; the stored answer may be up to 200 characters.
MODEL_MAX_CHARS = 100
# Phones send ~1600px JPEGs of a few hundred KB; anything much bigger isn't from the app.
MODEL_MAX_PHOTO_BYTES = 2 * 1024 * 1024
WINDOW = timedelta(hours=1)

# Things a player types to talk to the model rather than answer the question. Kept narrow:
# real answers (product names, prices, aisle numbers, colours) must never match.
_INSTRUCTIONS = re.compile(
    r"""
    \b(?:ignore|forget|override)\b.{0,40}?\b(?:instructions?|rules|prompts?|above|previous)\b
    | \bdisregard\b
    | ^(?:system|assistant|developer|user)\s*:      # role markers
    | \b(?:assistant|developer)\s*:
    | <\| | \|> | \[/?inst\] | <</?sys>>           # chat template tokens
    | \byou\s+are\s+now\b
    | \bnew\s+instructions?\b
    | \bsystem\s+prompt\b
    | \b(?:mark|grade)\b.{0,30}?\b(?:correct|right)\b
    | ```                                          # markdown code fence
    | \{\s*"                                       # a JSON object
    | \bverdict"?\s*[:=]
    """,
    re.IGNORECASE | re.VERBOSE,
)


def screen(answer: str) -> str | None:
    """Why a cleaned answer mustn't go to the model (the host judges it), or None if it may."""
    if len(answer) > MODEL_MAX_CHARS:
        return "Too long for the judge"
    if _INSTRUCTIONS.search(answer):
        return "Looks like instructions to the judge"
    return None


class Budget:
    """How many model calls are left: per game (counted from the stored judgements, so it
    survives a restart) and across all games in a rolling hour (in memory: one process)."""

    def __init__(self, per_game: int, per_hour: int, clock: ClockFn) -> None:
        self.per_game = per_game
        self.per_hour = per_hour
        self._clock = clock
        self._recent: deque[datetime] = deque()
        self._games: dict[str, int] = {}  # calls per game, seeded from the DB on first use

    def refusal(self, conn: sqlite3.Connection, game_id: str) -> str | None:
        """Why the next call for this game isn't allowed, or None if it is."""
        since = self._clock() - WINDOW
        while self._recent and self._recent[0] <= since:
            self._recent.popleft()
        if len(self._recent) >= self.per_hour:
            return "The judge is busy (hourly limit); please judge this one"
        if game_id not in self._games:
            self._games[game_id] = repo.count_model_calls(conn, game_id)
        if self._games[game_id] >= self.per_game:
            return "This game has used up its judge budget; please judge this one"
        return None

    def spend(self, game_id: str) -> None:
        """Count one call (after `refusal` allowed it)."""
        self._recent.append(self._clock())
        self._games[game_id] += 1
