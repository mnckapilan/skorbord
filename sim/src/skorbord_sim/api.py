"""HTTP access for one actor (a phone or the host), recording every request."""

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from skorbord_sim.net import FlakyTransport, Network
from skorbord_sim.record import Recorder, Request

_ID_AFTER = re.compile(
    r"/(games|join|teams|players|submissions|adjustments|items)/(?!photo(?:/|$))([^/?]+)"
)


def route_of(path: str) -> str:
    """`/api/games/abc123/teams/x1` -> `/api/games/{id}/teams/{id}`."""
    return _ID_AFTER.sub(lambda m: f"/{m.group(1)}/{{id}}", path.split("?")[0])


@dataclass
class Sent:
    """A mutation as a player experienced it: the final response (None if every try failed),
    how many tries it took, and how many tries may have reached the server without the phone
    hearing back (lost responses: possible duplicates)."""

    response: httpx.Response | None
    tries: int
    unknown: int

    @property
    def status(self) -> int | None:
        return None if self.response is None else self.response.status_code

    def json(self) -> Any:
        assert self.response is not None
        return self.response.json()


class Actor:
    def __init__(
        self,
        name: str,
        base_url: str,
        net: Network,
        recorder: Recorder,
        headers: dict[str, str] | None = None,
        timeout: float = 15,  # the app gives up on a request after 15 s
    ) -> None:
        self.name = name
        self.net = net
        self.recorder = recorder
        self.headers = dict(headers or {})
        self.maybe_sent = False
        self.client = httpx.AsyncClient(
            base_url=base_url,
            transport=FlakyTransport(net),
            timeout=httpx.Timeout(timeout, connect=10),
            headers={"User-Agent": "skorbord-sim"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        mutation: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> httpx.Response | None:
        """One try. None when the network failed (the error is recorded)."""
        start = time.monotonic()
        status: int | None = None
        error: str | None = None
        response: httpx.Response | None = None
        try:
            response = await self.client.request(
                method, path, headers={**self.headers, **(headers or {})}, **kwargs
            )
            status = response.status_code
        except httpx.HTTPError as e:
            error = f"{type(e).__name__}: {e}"[:200]
            # A connect error never reached the server; anything later may have.
            self.maybe_sent = not isinstance(e, httpx.ConnectError | httpx.ConnectTimeout)
        finally:
            self.recorder.request(
                Request(
                    scenario=self.recorder.scenario,
                    actor=self.name,
                    method=method,
                    route=route_of(path),
                    status=status,
                    error=error,
                    sent=start,
                    ms=(time.monotonic() - start) * 1000,
                    mutation=mutation,
                )
            )
        if response is not None and response.status_code >= 500:
            self.recorder.finding(
                "no-5xx",
                "fail",
                f"{method} {route_of(path)} returned {response.status_code}",
                actor=self.name,
                body=response.text[:300],
            )
        return response

    async def get(self, path: str, **kwargs: Any) -> httpx.Response | None:
        return await self.request("GET", path, **kwargs)

    async def get_json(self, path: str, tries: int = 3, **kwargs: Any) -> Any:
        """GET with the app's query retry (and patience while offline); None if it never
        worked."""
        for attempt in range(tries):
            await self.net.wait_online()
            r = await self.get(path, **kwargs)
            if r is not None and r.status_code < 500:
                return r.json() if r.status_code == 200 else None
            await asyncio.sleep(0.5 * (attempt + 1))
        return None

    async def send(self, method: str, path: str, *, taps: int = 4, **kwargs: Any) -> Sent:
        """A mutation the way a player does it: tap, and if nothing comes back, wait for signal
        and tap again (up to `taps` times)."""
        unknown = 0
        for tap in range(1, taps + 1):
            await self.net.wait_online()
            r = await self.request(method, path, mutation=True, **kwargs)
            if r is not None:
                return Sent(r, tap, unknown)
            if self.maybe_sent:
                unknown += 1
            await asyncio.sleep(self.net.rng.uniform(1, 3))
        return Sent(None, taps, unknown)
