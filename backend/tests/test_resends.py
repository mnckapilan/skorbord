"""Resends after a lost reply: a join or an answer sent again with the same `request_id`
returns what was stored the first time (no ghost player, no "name taken", no duplicate)."""

from fastapi.testclient import TestClient

from helpers import add_team, bearer, create_game, join

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg-bytes" * 10
KEY = "k" * 16


def test_a_resent_join_returns_the_same_player(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    blues = add_team(client, game, "Blues")
    url = f"/api/join/{reds['invite_code']}"
    first = client.post(url, json={"name": "Ann", "request_id": KEY})
    assert first.status_code == 201
    again = client.post(url, json={"name": "Ann", "request_id": KEY})
    assert again.status_code == 201
    assert again.json() == first.json()
    # Without the id (or with another), the name is taken as before.
    assert client.post(url, json={"name": "Ann"}).status_code == 409
    assert client.post(url, json={"name": "Ann", "request_id": "x" * 16}).status_code == 409
    # The id only counts on the same team's link.
    other = client.post(
        f"/api/join/{blues['invite_code']}", json={"name": "Ann", "request_id": KEY}
    )
    assert other.status_code == 409
    roster = client.get(game.path).json()["teams"][0]["players"]
    assert [p["name"] for p in roster] == ["Ann"]
    # Ids must look random.
    bad = client.post(url, json={"name": "Bob", "request_id": "short"})
    assert bad.status_code == 422


def test_a_resent_answer_is_stored_once(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    ann = join(client, reds["invite_code"], "Ann")
    bob = join(client, reds["invite_code"], "Bob")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200
    body = {"challenge_id": "warmup-quiz-1", "answer": "aisle 7", "request_id": KEY}
    first = client.post("/api/submissions", json=body, headers=bearer(ann))
    again = client.post("/api/submissions", json=body, headers=bearer(ann))
    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json()["id"] == first.json()["id"]
    # Another player's id space is their own.
    theirs = client.post("/api/submissions", json=body, headers=bearer(bob))
    assert theirs.json()["id"] != first.json()["id"]
    log = client.get(f"{game.path}/judging", headers=game.admin).json()
    assert len(log) == 2
    # A resend after the round ended still gets its (on-time) answer back.
    assert client.post(f"{game.path}/rounds/end", headers=game.admin).status_code == 200
    late = client.post("/api/submissions", json=body, headers=bearer(ann))
    assert (late.status_code, late.json()["id"]) == (201, first.json()["id"])


def test_a_resent_photo_is_stored_once(client: TestClient) -> None:
    game = create_game(client)
    reds = add_team(client, game, "Reds")
    ann = join(client, reds["invite_code"], "Ann")
    assert client.post(f"{game.path}/rounds/next", headers=game.admin).status_code == 200

    def send() -> dict[str, str]:
        r = client.post(
            "/api/submissions/photo",
            data={"challenge_id": "warmup-photo-1", "request_id": KEY},
            files={"photo": ("p.jpg", JPEG, "image/jpeg")},
            headers=bearer(ann),
        )
        assert r.status_code == 201, r.text
        sent: dict[str, str] = r.json()
        return sent

    assert send()["id"] == send()["id"]
    gallery_rows = client.get(f"{game.path}/judging", headers=game.admin).json()
    assert len(gallery_rows) == 1
