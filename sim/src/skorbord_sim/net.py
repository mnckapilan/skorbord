"""Simulated phone connections: latency, jitter, dropped requests, lost responses, slow uploads
and offline spells, as an httpx transport wrapper.

Each phone gets its own `Network` (seeded, so a run can be repeated) built from a profile.
"""

import asyncio
import random
import time
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Profile:
    name: str
    latency_ms: float  # one way, added before the request and before the response
    jitter_ms: float
    drop: float  # chance the request never reaches the server (connect error)
    lost_response: float  # chance the server handles it but the reply never arrives
    upload_kbps: float | None  # request bodies are sent at this rate (None: no limit)
    offline_every_s: float | None = None  # mean seconds between offline spells
    offline_for_s: tuple[float, float] = (5, 20)


PROFILES = {
    p.name: p
    for p in (
        Profile("wifi", 15, 5, 0, 0, None),
        Profile("store-4g", 150, 80, 0.01, 0, 2000),
        Profile("weak", 600, 300, 0.05, 0.01, 400),
        Profile("flapping", 200, 100, 0.02, 0, 1000, offline_every_s=45),
        Profile("lost-response", 120, 60, 0, 0.15, 2000),
    )
}


class Offline(httpx.ConnectError):
    """The phone has no connection right now."""


class Network:
    """One phone's connection. Offline spells are scheduled lazily from the profile, or forced
    with `go_offline` (e.g. everyone losing signal at once)."""

    def __init__(self, profile: Profile, seed: int) -> None:
        self.profile = profile
        self.rng = random.Random(seed)
        self._offline_until = 0.0
        self._next_spell = self._schedule(time.monotonic())
        self.stats = {"dropped": 0, "lost_responses": 0, "offline_refusals": 0}

    def _schedule(self, now: float) -> float:
        every = self.profile.offline_every_s
        return float("inf") if every is None else now + self.rng.expovariate(1 / every)

    def go_offline(self, seconds: float) -> None:
        self._offline_until = max(self._offline_until, time.monotonic() + seconds)

    def is_offline(self) -> bool:
        now = time.monotonic()
        if now >= self._next_spell:
            lo, hi = self.profile.offline_for_s
            self._offline_until = max(self._offline_until, now + self.rng.uniform(lo, hi))
            self._next_spell = self._schedule(self._offline_until)
        return now < self._offline_until

    async def wait_online(self) -> None:
        while self.is_offline():
            await asyncio.sleep(0.25)

    def delay(self) -> float:
        p = self.profile
        return max(0.0, self.rng.gauss(p.latency_ms, p.jitter_ms)) / 1000

    def roll(self, chance: float) -> bool:
        return chance > 0 and self.rng.random() < chance


class FlakyTransport(httpx.AsyncBaseTransport):
    """Wraps a real transport with a phone's `Network`."""

    def __init__(self, net: Network, inner: httpx.AsyncBaseTransport | None = None) -> None:
        self.net = net
        self.inner = inner or httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        net = self.net
        if net.is_offline():
            net.stats["offline_refusals"] += 1
            raise Offline("offline", request=request)
        await asyncio.sleep(net.delay())
        if net.roll(net.profile.drop):
            net.stats["dropped"] += 1
            raise httpx.ConnectError("simulated drop", request=request)
        body = await request.aread()
        if net.profile.upload_kbps and body:
            await asyncio.sleep(len(body) * 8 / 1000 / net.profile.upload_kbps)
        response = await self.inner.handle_async_request(request)
        if request.url.path.endswith("/api/events"):
            return response  # streaming: the SSE listener simulates its own drops
        if net.roll(net.profile.lost_response):
            await response.aread()
            await response.aclose()
            net.stats["lost_responses"] += 1
            raise httpx.ReadTimeout("simulated lost response", request=request)
        await asyncio.sleep(net.delay())
        if net.is_offline():  # the signal went while the reply was on its way
            await response.aclose()
            raise httpx.ReadError("went offline mid-response", request=request)
        return response

    async def aclose(self) -> None:
        await self.inner.aclose()
