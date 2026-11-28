import gzip
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpers import BILLY, CANDLE, GameCtx, add_team, bearer, build_catalogue, create_game, join
from skorbord import api
from skorbord.settings import DEFAULT_ADMIN_KEY, Settings

OPERATOR = {"X-Admin-Token": DEFAULT_ADMIN_KEY}
ITEM = "scavenger-item-1"  # game.py: a soft toy under £5
AISLE = "scavenger-quiz-2"  # game.py: BILLY's aisle, from the catalogue


@pytest.fixture
def db_bytes(tmp_path: Path) -> bytes:
    return build_catalogue(tmp_path / "upload.db").read_bytes()


@pytest.fixture
def loaded(settings: Settings, app: FastAPI) -> Iterator[TestClient]:
    """A client whose server starts with a catalogue already on disk."""
    settings.catalogue_path.parent.mkdir(parents=True)
    build_catalogue(settings.catalogue_path)
    with TestClient(app) as c:
        yield c


def upload(client: TestClient, body: bytes, **headers: str) -> Any:
    return client.put("/api/catalogue", content=body, headers={**OPERATOR, **headers})


def test_status_without_catalogue(client: TestClient) -> None:
    game = create_game(client)
    assert client.get(f"{game.path}/catalogue").status_code == 403
    body = client.get(f"{game.path}/catalogue", headers=game.admin).json()
    assert body == {
        "loaded": False,
        "snapshot_date": None,
        "fetched_at": None,
        "store": None,
        "products": 0,
        "missing_items": [BILLY],
    }
    for url in (f"{game.path}/catalogue/items?q=billy", f"{game.path}/catalogue/items/{BILLY}"):
        r = client.get(url, headers=game.admin)
        assert r.status_code == 404
        assert r.json()["detail"] == "IKEA catalogue not found."


def test_upload_needs_the_admin_key(client: TestClient, db_bytes: bytes) -> None:
    game = create_game(client)
    assert client.put("/api/catalogue", content=db_bytes).status_code == 403
    r = client.put("/api/catalogue", content=db_bytes, headers=game.admin)
    assert r.status_code == 403  # a per-game admin token is not enough
    assert client.get(f"{game.path}/catalogue", headers=game.admin).json()["loaded"] is False


def test_upload_raw(client: TestClient, settings: Settings, db_bytes: bytes) -> None:
    queue = client.app.state.broker.subscribe()  # type: ignore[attr-defined]
    r = upload(client, db_bytes)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "loaded": True,
        "snapshot_date": "2026-11-28",
        "fetched_at": "2026-11-28T14:27:23+00:00",
        "store": "144",
        "products": 6,
        "missing_items": [],
    }
    assert not queue.empty()
    assert settings.catalogue_path.read_bytes() == db_bytes
    assert [p.name for p in settings.catalogue_path.parent.iterdir()] == ["ikea.db"]
    game = create_game(client)
    assert client.get(f"{game.path}/catalogue", headers=game.admin).json()["products"] == 6


def test_upload_gzipped(client: TestClient, settings: Settings, db_bytes: bytes) -> None:
    r = upload(client, gzip.compress(db_bytes), **{"Content-Encoding": "gzip"})
    assert r.status_code == 200, r.text
    assert settings.catalogue_path.read_bytes() == db_bytes


def test_upload_rejects_bad_files(client: TestClient, settings: Settings, db_bytes: bytes) -> None:
    assert upload(client, db_bytes).status_code == 200
    r = upload(client, b"definitely not sqlite" * 500)
    assert r.status_code == 400
    assert r.json()["detail"].startswith("Not a catalogue file")
    r = upload(client, b"not gzip either", **{"Content-Encoding": "gzip"})
    assert r.status_code == 400
    # The loaded catalogue is untouched and no upload is left behind.
    assert settings.catalogue_path.read_bytes() == db_bytes
    assert [p.name for p in settings.catalogue_path.parent.iterdir()] == ["ikea.db"]


def test_upload_too_large(
    client: TestClient, settings: Settings, db_bytes: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "MAX_CATALOGUE_BYTES", 1000)
    r = upload(client, db_bytes)
    assert r.status_code == 413
    assert list(settings.catalogue_path.parent.iterdir()) == []


def test_loads_catalogue_at_startup_and_looks_up(loaded: TestClient) -> None:
    game = create_game(loaded)
    status = loaded.get(f"{game.path}/catalogue", headers=game.admin).json()
    assert (status["loaded"], status["missing_items"]) == (True, [])
    r = loaded.get(f"{game.path}/catalogue/items/002.638.50", headers=game.admin)
    assert r.status_code == 200
    billy = r.json()
    assert (billy["name"], billy["price_gbp"], billy["quantity"]) == ("BILLY", 55.0, 122)
    assert billy["locations"] == [{"area": "Self serve furniture area", "aisle": "07", "bin": "00"}]
    r = loaded.get(f"{game.path}/catalogue/items/99999999", headers=game.admin)
    assert r.status_code == 404
    assert r.json()["detail"] == "Item not found."
    hits = loaded.get(f"{game.path}/catalogue/items?q=hökgök", headers=game.admin).json()
    assert [h["item_no"] for h in hits] == [CANDLE]
    assert loaded.get(f"{game.path}/catalogue/items?q=", headers=game.admin).status_code == 422
    # Lookups are for the host only.
    assert loaded.get(f"{game.path}/catalogue/items?q=billy").status_code == 403
    assert loaded.get(f"{game.path}/catalogue/items/{BILLY}").status_code == 403


def _scavenger_player(client: TestClient) -> tuple[GameCtx, dict[str, Any]]:
    game = create_game(client)
    team = add_team(client, game, "Reds")
    player = join(client, team["invite_code"], "Ann")
    for action in ("next", "end", "next"):  # warm-up, break, scavenger hunt
        assert client.post(f"{game.path}/rounds/{action}", headers=game.admin).status_code == 200
    return game, player


def _submit(client: TestClient, player: dict[str, Any], challenge_id: str, answer: str) -> Any:
    r = client.post(
        "/api/submissions",
        json={"challenge_id": challenge_id, "answer": answer},
        headers=bearer(player),
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_item_answers_scored_from_catalogue(loaded: TestClient) -> None:
    game, ann = _scavenger_player(loaded)
    assert _submit(loaded, ann, AISLE, "Aisle 7")["result"] == "correct"
    assert _submit(loaded, ann, ITEM, "002.638.50")["result"] == "incorrect"  # not a soft toy
    mine = loaded.get("/api/me/submissions", headers=bearer(ann)).json()
    assert {s["challenge_id"]: s["result"] for s in mine} == {
        AISLE: "correct",
        ITEM: "incorrect",
    }
    board = loaded.get(f"{game.path}/leaderboard").json()
    assert board["teams"][0]["points"] == 1


def test_item_answers_wait_for_the_host_without_catalogue(client: TestClient) -> None:
    _, ann = _scavenger_player(client)
    assert _submit(client, ann, AISLE, "Aisle 7")["result"] == "pending"
    assert _submit(client, ann, ITEM, "00263850")["result"] == "pending"
