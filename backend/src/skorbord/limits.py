"""Rate limits: in-memory token buckets and live-update stream caps.

In memory is enough: there is one process (rule 7), and a restart forgetting the buckets is
harmless. Clients are told apart by IP for anything that happens before a player has a token
(creating a game, joining) and by player token after that, because a store full of phones
often shares one IP (the store's Wi-Fi, or a carrier's NAT).
"""

import math
import secrets
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from skorbord.settings import Settings


@dataclass(frozen=True)
class Rule:
    """Up to `burst` requests at once, refilling the whole burst over `per_seconds`."""

    name: str
    burst: int
    per_seconds: float
    detail: str  # shown to the player; `{wait}` becomes e.g. "20 seconds"


# Per IP. Generous: a host running a few games (or the simulator) must never hit it.
CREATE_GAME = Rule("create-game", 20, 3600, "Too many new games from here. Try again {wait}.")
# Per IP. Several games in one venue (or the simulator) joining over one Wi-Fi, with retries,
# fit easily; guessing codes is stopped by JOIN_MISS, and games cap their players.
JOIN = Rule("join", 300, 600, "Too many players joining from this network. Try again {wait}.")
# Per IP, counting only codes that match no game: guessing join codes stops here.
JOIN_MISS = Rule("join-miss", 20, 600, "Too many wrong game codes. Try again {wait}.")
# Per player token: answers, photos, hints and team changes.
SEND = Rule("send", 30, 60, "You're sending too fast. Try again {wait}.")
# Per game, for the host's changes (rounds, teams, points). ADMIN_KEY is never limited.
HOST = Rule("host", 120, 60, "Too many changes at once. Try again {wait}.")

STREAMS_PER_IP = 60  # live-update connections: a store's phones, the host and a big screen
STREAMS_TOTAL = 1000
_MAX_KEYS = 50_000  # buckets kept before refilled ones are dropped


def _wait(seconds: float) -> str:
    if seconds < 90:
        n = max(1, math.ceil(seconds))
        return f"in {n} second{'s' if n != 1 else ''}"
    return f"in {math.ceil(seconds / 60)} minutes"


def too_many(rule: Rule, seconds: float) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=rule.detail.format(wait=_wait(seconds)),
        headers={"Retry-After": str(max(1, math.ceil(seconds)))},
    )


class Limiter:
    def __init__(self, enabled: bool = True, clock: Callable[[], float] = time.monotonic) -> None:
        self.enabled = enabled
        self._clock = clock
        # (rule, key) -> (tokens, when, rule.per_seconds)
        self._buckets: dict[tuple[str, str], tuple[float, float, float]] = {}
        self._streams: Counter[str] = Counter()

    def _tokens(self, rule: Rule, key: str, now: float) -> float:
        tokens, when, _ = self._buckets.get((rule.name, key), (rule.burst, now, 0))
        return min(rule.burst, tokens + (now - when) * rule.burst / rule.per_seconds)

    def _wait_for(self, rule: Rule, tokens: float) -> float:
        return (1 - tokens) * rule.per_seconds / rule.burst

    def check(self, rule: Rule, key: str) -> None:
        """Raise 429 if `key` has nothing left, without using anything up."""
        if not self.enabled:
            return
        tokens = self._tokens(rule, key, self._clock())
        if tokens < 1:
            raise too_many(rule, self._wait_for(rule, tokens))

    def take(self, rule: Rule, key: str) -> None:
        """Use up one request for `key`, or raise 429 if it has none left."""
        if not self.enabled:
            return
        now = self._clock()
        tokens = self._tokens(rule, key, now)
        if tokens < 1:
            raise too_many(rule, self._wait_for(rule, tokens))
        if len(self._buckets) >= _MAX_KEYS:
            self._prune(now)
        self._buckets[(rule.name, key)] = (tokens - 1, now, rule.per_seconds)

    def _prune(self, now: float) -> None:
        """Forget buckets that have filled up again (they'd start full anyway)."""
        self._buckets = {k: v for k, v in self._buckets.items() if now - v[1] < v[2]}

    def open_stream(self, ip: str) -> bool:
        """Count a new live-update connection from `ip`; False if it's one too many."""
        if self.enabled and (
            self._streams[ip] >= STREAMS_PER_IP or self._streams.total() >= STREAMS_TOTAL
        ):
            return False
        self._streams[ip] += 1
        return True

    def close_stream(self, ip: str) -> None:
        self._streams[ip] -= 1
        if self._streams[ip] <= 0:
            del self._streams[ip]


def get_limiter(request: Request) -> Limiter:
    limiter: Limiter = request.app.state.limiter
    return limiter


def client_ip(request: Request) -> str:
    """The client's IP. Railway's edge sets `X-Real-IP` (replacing any the client sent);
    without it (local runs, tests) it's the connecting address."""
    settings: Settings = request.app.state.settings
    if settings.client_ip_header and (ip := request.headers.get(settings.client_ip_header)):
        return ip.strip()
    return request.client.host if request.client else "unknown"


def is_operator(request: Request) -> bool:
    """The request carries the server's ADMIN_KEY (never rate limited)."""
    settings: Settings = request.app.state.settings
    given = request.headers.get("x-admin-token", "").encode()
    return secrets.compare_digest(given, settings.admin_key.get_secret_value().encode())


def per_ip(rule: Rule) -> Callable[[Request], object]:
    """A dependency using up one of `rule` for the client's IP (the operator skips it)."""

    async def dependency(request: Request) -> None:
        if not is_operator(request):
            get_limiter(request).take(rule, client_ip(request))

    return dependency


async def per_player(request: Request) -> None:
    """Use up one `SEND` for the player's token. A missing token is left to auth (401)."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        get_limiter(request).take(SEND, token)


LimiterDep = Annotated[Limiter, Depends(get_limiter)]
ClientIp = Annotated[str, Depends(client_ip)]
PlayerSend = Depends(per_player)
