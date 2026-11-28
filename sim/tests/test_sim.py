"""The sim's own logic: the score oracle, the network faults, the ledger, the images."""

from pathlib import Path
from typing import Any

import httpx
import pytest
from skorbord.game import CONTENT

from skorbord_sim import images
from skorbord_sim.api import route_of
from skorbord_sim.checks import expected_scores
from skorbord_sim.game import Ledger, Run
from skorbord_sim.net import FlakyTransport, Network, Profile
from skorbord_sim.record import Recorder


def test_routes_hide_ids() -> None:
    assert route_of("/api/games/ab12/teams/x9/rotate-invite?x=1") == (
        "/api/games/{id}/teams/{id}/rotate-invite"
    )
    assert route_of("/api/join/Zx_9") == "/api/join/{id}"
    assert route_of("/api/submissions/photo") == "/api/submissions/photo"


def _run(tmp_path: Path) -> Run:
    run = Run("t", "http://x", Recorder(tmp_path), Ledger(tmp_path / "l.jsonl"))
    run.teams = [{"id": "A"}, {"id": "B"}, {"id": "C"}]
    return run


def _e(team: str, cid: str, at: str, result: str = "correct", **kw: Any) -> dict[str, Any]:
    return {
        "team_id": team,
        "challenge_id": cid,
        "created_at": at,
        "result": result,
        "answer": kw.pop("answer", None),
        "price_gbp": None,
        "value": None,
        **kw,
    }


def test_oracle_scores_races_guesses_hunts_hints_and_adjustments(tmp_path: Path) -> None:
    run = _run(tmp_path)
    run.hints = [("B", "palindrome"), ("B", "palindrome")]  # asked twice, paid once
    log = [  # newest first
        _e("A", "warmup-store", "t9", "incorrect", answer="Wembley"),  # A changed to wrong
        _e("A", "warmup-store", "t1", answer="Croydon"),
        _e("B", "warmup-store", "t2", answer="Croydon"),
        _e("B", "palindrome", "t7"),  # third: 15
        _e("C", "palindrome", "t5"),  # second: 25
        _e("A", "palindrome", "t3"),  # first: 40
        _e("A", "warmup-players", "t4", answer="12", value=12),  # 12 players, places (10,)
        _e("B", "warmup-players", "t4", answer="13", value=12),
        _e("A", "cheapest-lamp", "t6", price_gbp=0.75),  # lowest wins 40
        _e("B", "cheapest-lamp", "t7", price_gbp=2.4),  # 40 * 0.75/2.4 = 12.5 -> 13
        _e("C", "dearest-seat", "t8", price_gbp=None),  # host approved, no price: 1
    ]
    adjustments = [{"team_id": "C", "points": -20}]
    run.recorder.close()
    assert expected_scores(run, log, adjustments) == {
        "A": 0 + 40 + 10 + 40,
        "B": 10 + 15 + 0 + 13 - 10,
        "C": 25 + 1 - 20,
    }


async def test_network_faults(tmp_path: Path) -> None:
    hits = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(request.url.path)
        return httpx.Response(200, json={"ok": True})

    def client(profile: Profile) -> httpx.AsyncClient:
        net = Network(profile, 1)
        transport = FlakyTransport(net, httpx.MockTransport(handler))
        return httpx.AsyncClient(transport=transport, base_url="http://x")

    lossy = Profile("lossy", 0, 0, 0, 1.0, None)
    async with client(lossy) as c:
        with pytest.raises(httpx.ReadTimeout):
            await c.post("/api/submissions", json={})
    assert hits == ["/api/submissions"]  # it reached the server: a possible duplicate

    down = Profile("down", 0, 0, 1.0, 0, None)
    async with client(down) as c:
        with pytest.raises(httpx.ConnectError):
            await c.get("/api/health")
    assert len(hits) == 1

    net = Network(Profile("ok", 0, 0, 0, 0, 10_000), 1)
    net.go_offline(60)
    assert net.is_offline()
    async with httpx.AsyncClient(
        transport=FlakyTransport(net, httpx.MockTransport(handler)), base_url="http://x"
    ) as c:
        with pytest.raises(httpx.ConnectError):
            await c.get("/api/health")


def test_ledger_tracks_open_games(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "l.jsonl")
    assert ledger.open_games() == []
    ledger.add("http://a", "g1", "tok1", "[sim] one")
    ledger.add("http://a", "g2", "tok2", "[sim] two")
    ledger.add("http://b", "g3", "tok3", "[sim] three")
    ledger.deleted("http://a", "g1")
    assert [g["game_id"] for g in ledger.open_games("http://a")] == ["g2"]
    assert len(ledger.open_games()) == 2


def test_images_are_real_jpegs_and_pngs() -> None:
    tag = images.price_tag(
        name="NOJIG", type_="Organiser", measure=None, price=0.25, item_no="60477037", previous=0.5
    )
    assert tag.startswith(b"\xff\xd8\xff")
    assert 20_000 < len(tag) < 1_000_000
    assert images.png().startswith(b"\x89PNG")
    assert images.logo() != images.logo(1)
    assert len(images.TOO_BIG) > 10 * 1024 * 1024


def test_content_has_what_the_scenarios_use() -> None:
    from skorbord_sim.answers import SEARCHES
    from skorbord_sim.scenarios import MAIN, WARMUP

    ids = {c.id for c in CONTENT.challenges()}
    assert set(SEARCHES) <= ids
    assert {"warmup-store", "warmup-logo", "warmup-selfie", "warmup-players"} <= set(WARMUP)
    assert {"palindrome", "soft-toy", "kallax-aisle", "cheapest-lamp"} <= set(MAIN)
