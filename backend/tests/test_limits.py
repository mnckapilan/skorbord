from collections.abc import Iterator
from typing import Any, cast

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from helpers import FakeJudge, add_team, bearer, create_game, join, join_code
from sample_content import SAMPLE
from skorbord import limits
from skorbord.app import create_app
from skorbord.limits import CREATE_GAME, HOST, JOIN, JOIN_MISS, SEND, Limiter, Rule, client_ip
from skorbord.settings import DEFAULT_ADMIN_KEY, Settings

RULE = Rule("test", 3, 30, "Slow down. Try again {wait}.")
OPERATOR = {"X-Admin-Token": DEFAULT_ADMIN_KEY}


class Ticker:
    """A controllable monotonic clock, in seconds."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def ticker() -> Ticker:
    return Ticker()


@pytest.fixture
def limited(settings: Settings, ticker: Ticker) -> Iterator[TestClient]:
    on = settings.model_copy(update={"rate_limits": True})
    app = create_app(on, judge=FakeJudge(), content=SAMPLE)
    with TestClient(app) as c:
        app.state.limiter = Limiter(clock=ticker)
        yield c


def ip(addr: str) -> dict[str, str]:
    return {"X-Real-IP": addr}


def limiter_of(client: TestClient) -> Limiter:
    return cast(Limiter, cast(FastAPI, client.app).state.limiter)


def exhaust(limiter: Limiter, rule: Rule, key: str) -> None:
    """Use up what's left of `key`'s burst."""
    while True:
        try:
            limiter.take(rule, key)
        except HTTPException:
            return


# --- the token bucket ----------------------------------------------------------------------


def test_bucket_allows_a_burst_then_refuses_with_retry_after(ticker: Ticker) -> None:
    limiter = Limiter(clock=ticker)
    exhaust(limiter, RULE, "a")
    with pytest.raises(HTTPException) as caught:
        limiter.take(RULE, "a")
    exc = caught.value
    assert exc.status_code == 429
    assert exc.headers == {"Retry-After": "10"}  # one request refills every 30 / 3 s
    assert exc.detail == "Slow down. Try again in 10 seconds."
    limiter.take(RULE, "b")  # other keys have their own bucket


def test_bucket_refills_over_time(ticker: Ticker) -> None:
    limiter = Limiter(clock=ticker)
    exhaust(limiter, RULE, "a")
    ticker.now += 9.5
    with pytest.raises(HTTPException, match="in 1 second\\."):
        limiter.take(RULE, "a")
    ticker.now += 0.5
    limiter.take(RULE, "a")
    ticker.now += 1000  # a long wait refills the burst, never more
    exhaust(limiter, RULE, "a")
    with pytest.raises(HTTPException):
        limiter.take(RULE, "a")


def test_check_does_not_use_anything_up(ticker: Ticker) -> None:
    limiter = Limiter(clock=ticker)
    for _ in range(10):
        limiter.check(RULE, "a")
    exhaust(limiter, RULE, "a")
    with pytest.raises(HTTPException):
        limiter.check(RULE, "a")


def test_long_waits_are_given_in_minutes(ticker: Ticker) -> None:
    limiter = Limiter(clock=ticker)
    exhaust(limiter, CREATE_GAME, "a")
    with pytest.raises(HTTPException, match="Try again in 3 minutes\\."):
        limiter.take(CREATE_GAME, "a")


def test_disabled_limiter_never_refuses(ticker: Ticker) -> None:
    limiter = Limiter(enabled=False, clock=ticker)
    for _ in range(10):
        limiter.take(RULE, "a")
        limiter.check(RULE, "a")
        assert limiter.open_stream("a")


def test_refilled_buckets_are_forgotten(ticker: Ticker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(limits, "_MAX_KEYS", 2)
    limiter = Limiter(clock=ticker)
    exhaust(limiter, RULE, "old")
    ticker.now += 30
    limiter.take(RULE, "recent")
    limiter.take(RULE, "new")  # over the cap: "old" has refilled and goes
    buckets = cast(dict[tuple[str, str], Any], limiter._buckets)
    assert set(buckets) == {("test", "recent"), ("test", "new")}


def test_streams_are_capped_per_ip_and_in_total(monkeypatch: pytest.MonkeyPatch) -> None:
    limiter = Limiter()
    for _ in range(limits.STREAMS_PER_IP):
        assert limiter.open_stream("a")
    assert not limiter.open_stream("a")
    limiter.close_stream("a")
    assert limiter.open_stream("a")
    monkeypatch.setattr(limits, "STREAMS_TOTAL", limits.STREAMS_PER_IP + 1)
    assert limiter.open_stream("b")
    assert not limiter.open_stream("c")


def test_client_ip_without_header_or_connection(settings: Settings) -> None:
    app = FastAPI()
    app.state.settings = settings.model_copy(update={"client_ip_header": ""})
    scope = {"type": "http", "headers": [(b"x-real-ip", b"1.2.3.4")], "app": app}
    assert client_ip(Request(scope)) == "unknown"
    scope["client"] = ("5.6.7.8", 1234)
    assert client_ip(Request(scope)) == "5.6.7.8"


# --- the API -------------------------------------------------------------------------------


def test_new_games_are_limited_per_ip(limited: TestClient) -> None:
    for _ in range(CREATE_GAME.burst):
        assert limited.post("/api/games", json={"title": "G"}, headers=ip("1.1.1.1")).is_success
    r = limited.post("/api/games", json={"title": "G"}, headers=ip("1.1.1.1"))
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "180"
    assert "Too many new games" in r.json()["detail"]
    other = limited.post("/api/games", json={"title": "G"}, headers=ip("2.2.2.2"))
    assert other.status_code == 201
    # The server's ADMIN_KEY is never limited.
    operator = {**ip("1.1.1.1"), **OPERATOR}
    assert limited.post("/api/games", json={"title": "G"}, headers=operator).status_code == 201


def test_without_the_proxy_header_the_connecting_address_counts(limited: TestClient) -> None:
    exhaust(limiter_of(limited), CREATE_GAME, "testclient")
    assert limited.post("/api/games", json={"title": "G"}).status_code == 429


def test_wrong_join_codes_lock_out_the_ip(limited: TestClient) -> None:
    game = create_game(limited)
    code = join_code(limited, game.id)
    for _ in range(JOIN_MISS.burst):
        assert limited.get("/api/join/ZZZZZZ", headers=ip("6.6.6.6")).status_code == 404
    # Even the right code is refused now, so guessing can't go on.
    assert limited.get(f"/api/join/{code}", headers=ip("6.6.6.6")).status_code == 429
    r = limited.post(f"/api/join/{code}", json={"name": "Eve"}, headers=ip("6.6.6.6"))
    assert r.status_code == 429
    # Right codes never count, and other networks are unaffected.
    for _ in range(JOIN_MISS.burst + 5):
        assert limited.get(f"/api/join/{code}", headers=ip("7.7.7.7")).status_code == 200


def test_joins_are_limited_per_ip(limited: TestClient) -> None:
    game = create_game(limited)
    code = join_code(limited, game.id)
    exhaust(limiter_of(limited), JOIN, "8.8.8.8")
    r = limited.post(f"/api/join/{code}", json={"name": "Ann"}, headers=ip("8.8.8.8"))
    assert r.status_code == 429
    r = limited.post(f"/api/join/{code}", json={"name": "Ann"}, headers=ip("9.9.9.9"))
    assert r.status_code == 201


def test_a_store_full_of_phones_on_one_ip_can_join(limited: TestClient) -> None:
    game = create_game(limited)
    team = add_team(limited, game, "Reds")
    for n in range(20):
        join(limited, team, f"Player {n}")  # all from the test client's one address


def test_player_sends_are_limited_per_token(limited: TestClient) -> None:
    game = create_game(limited)
    team = add_team(limited, game, "Reds")
    ann, bob = join(limited, team, "Ann"), join(limited, team, "Bob")
    pick = {"team_id": team["id"]}
    for _ in range(SEND.burst - 1):  # joining the team used one
        assert limited.put("/api/me/team", json=pick, headers=bearer(ann)).status_code == 200
    for path in ("/api/submissions", "/api/submissions/photo", "/api/hints"):
        r = limited.post(path, json={}, headers=bearer(ann))
        assert r.status_code == 429, path
    assert limited.post("/api/me/team", json={"name": "X"}, headers=bearer(ann)).status_code == 429
    assert limited.put("/api/me/team", json=pick, headers=bearer(bob)).status_code == 200
    # No token: left to auth, which refuses it.
    assert limited.post("/api/hints", json={"challenge_id": "x"}).status_code == 401


def test_host_changes_are_limited_but_not_reads_or_the_operator(limited: TestClient) -> None:
    game = create_game(limited)
    team = add_team(limited, game, "Reds")
    exhaust(limiter_of(limited), HOST, game.id)
    rename = {"name": "Blues"}
    path = f"{game.path}/teams/{team['id']}"
    assert limited.patch(path, json=rename, headers=game.admin).status_code == 429
    assert limited.get(f"{game.path}/admin", headers=game.admin).status_code == 200
    assert limited.patch(path, json=rename, headers=OPERATOR).status_code == 200


def test_live_connections_are_capped_per_ip(limited: TestClient) -> None:
    limiter = limiter_of(limited)
    for _ in range(limits.STREAMS_PER_IP):
        assert limiter.open_stream("3.3.3.3")
    r = limited.get("/api/events", headers=ip("3.3.3.3"))
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "30"
