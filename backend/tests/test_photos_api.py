from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helpers import (
    FakeClock,
    FakeJudge,
    GameCtx,
    add_team,
    bearer,
    create_game,
    join,
    join_code,
)
from sample_content import SAMPLE as CONTENT
from skorbord import photos
from skorbord.app import create_app
from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    QuizChallenge,
    Round,
)
from skorbord.settings import Settings

PHOTO = "warmup-photo-1"  # first_correct, judge "none"
QUIZ = "warmup-quiz-1"
LATER_PHOTO = "scavenger-photo-1"
FINALE_PHOTO = "finale-creative"  # best_by_deadline photo, double points
TOWER = "scavenger-tower"  # best_by_deadline, kind number

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg-bytes" * 10
PNG = b"\x89PNG\r\n\x1a\n" + b"png"
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 "


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.red = add_team(client, self.game, "Reds")
        self.blue = add_team(client, self.game, "Blues")
        self.ann = join(client, self.red, "Ann")
        self.bob = join(client, self.red, "Bob")
        self.cat = join(client, self.blue, "Cat")

    def round_action(self, action: str) -> None:
        r = self.client.post(f"{self.game.path}/rounds/{action}", headers=self.game.admin)
        assert r.status_code == 200, r.text

    def upload(
        self,
        who: dict[str, Any] | None,
        challenge_id: str,
        data: bytes = JPEG,
        mime: str = "image/jpeg",
    ) -> Any:
        return self.client.post(
            "/api/submissions/photo",
            data={"challenge_id": challenge_id},
            files={"photo": ("photo.jpg", data, mime)},
            headers=bearer(who) if who else {},
        )

    def uploaded(self, who: dict[str, Any], challenge_id: str, data: bytes = JPEG) -> Any:
        r = self.upload(who, challenge_id, data)
        assert r.status_code == 201, r.text
        return r.json()

    def log(self) -> list[dict[str, Any]]:
        r = self.client.get(f"{self.game.path}/judging", headers=self.game.admin)
        assert r.status_code == 200
        result: list[dict[str, Any]] = r.json()
        return result

    def review(self, submission_id: str, decision: str) -> Any:
        r = self.client.post(
            f"{self.game.path}/submissions/{submission_id}/review",
            json={"decision": decision},
            headers=self.game.admin,
        )
        assert r.status_code == 200, r.text
        return r.json()

    def mine(self, who: dict[str, Any]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self.client.get(
            "/api/me/submissions", headers=bearer(who)
        ).json()
        return result

    def finish(self) -> None:
        while True:
            phase = self.client.get(self.game.path).json()["clock"]["phase"]
            if phase == "finished":
                return
            self.round_action("next" if phase in ("lobby", "break") else "end")


def started(client: TestClient) -> World:
    w = World(client)
    w.round_action("next")
    return w


# --- uploading ---------------------------------------------------------------


def test_upload_counts_straight_away(client: TestClient, data_dir: Path) -> None:
    w = started(client)
    body = w.uploaded(w.ann, PHOTO)
    assert body["answer"] is None
    assert body["photo_url"].startswith("/photos/")
    assert body["photo_url"].endswith(".jpg")
    assert (body["result"], body["points"]) == ("correct", 10)
    assert body["player_name"] == "Ann"
    name = body["photo_url"].removeprefix("/photos/")
    assert (data_dir / "photos" / name).read_bytes() == JPEG
    assert w.mine(w.bob) == [body]  # the whole team sees it


def test_photo_names_are_random(client: TestClient) -> None:
    w = started(client)
    first = w.uploaded(w.ann, PHOTO)["photo_url"]
    second = w.uploaded(w.cat, PHOTO)["photo_url"]
    assert first != second
    assert len(first.removeprefix("/photos/").removesuffix(".jpg")) >= 32


@pytest.mark.parametrize(("data", "ext"), [(PNG, "png"), (WEBP, "webp")])
def test_png_and_webp_keep_their_type(client: TestClient, data: bytes, ext: str) -> None:
    w = started(client)
    assert w.uploaded(w.ann, PHOTO, data)["photo_url"].endswith(f".{ext}")


def test_upload_publishes(client: TestClient) -> None:
    w = started(client)
    queue = client.app.state.broker.subscribe()  # type: ignore[attr-defined]
    w.uploaded(w.ann, PHOTO)
    assert not queue.empty()


def test_upload_requires_a_player(client: TestClient) -> None:
    w = started(client)
    assert w.upload(None, PHOTO).status_code == 401


def test_upload_needs_an_image(client: TestClient) -> None:
    w = started(client)
    r = w.upload(w.ann, PHOTO, b"<html>not a photo</html>", "image/jpeg")
    assert r.status_code == 415
    assert r.json()["detail"] == "That doesn't look like a photo."
    assert w.mine(w.ann) == []


def test_upload_too_big(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    w = started(client)
    monkeypatch.setattr(photos, "MAX_BYTES", len(JPEG) - 1)
    r = w.upload(w.ann, PHOTO)
    assert r.status_code == 413
    assert r.json()["detail"] == "That photo is too big."


def test_upload_needs_an_open_challenge(client: TestClient) -> None:
    w = World(client)
    r = w.upload(w.ann, PHOTO)
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge isn't open."
    w.round_action("next")
    assert w.upload(w.ann, LATER_PHOTO).status_code == 409
    assert w.upload(w.ann, "nope").status_code == 404


def test_one_photo_per_team(client: TestClient, data_dir: Path) -> None:
    w = started(client)
    w.uploaded(w.ann, PHOTO)
    r = w.upload(w.bob, PHOTO)
    assert r.status_code == 409
    assert r.json()["detail"] == "Your team's answer is locked."  # a find locks once it counts
    assert len(list((data_dir / "photos").iterdir())) == 1  # the refused photo isn't kept
    assert w.upload(w.cat, PHOTO).status_code == 201  # other teams still can


def test_photo_endpoint_refuses_text_challenges(client: TestClient) -> None:
    w = started(client)
    r = w.upload(w.ann, QUIZ)
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge doesn't take a photo."


def test_number_kind_best_by_deadline_takes_no_photo(client: TestClient) -> None:
    w = World(client)
    w.round_action("next")
    w.round_action("end")
    w.round_action("next")
    assert w.upload(w.ann, TOWER).status_code == 409
    assert w.uploaded(w.ann, LATER_PHOTO)["result"] == "checking"  # judged by the model


def test_text_endpoint_refuses_photo_challenges(client: TestClient) -> None:
    w = started(client)
    r = client.post(
        "/api/submissions", json={"challenge_id": PHOTO, "answer": "x"}, headers=bearer(w.ann)
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "This challenge takes a photo."


def test_photo_points_count_on_the_leaderboard(client: TestClient) -> None:
    w = World(client)
    w.round_action("next")
    w.uploaded(w.ann, PHOTO)
    w.finish()
    board = client.get(f"{w.game.path}/leaderboard").json()
    red = next(t for t in board["teams"] if t["team_id"] == w.red["id"])
    assert red["points"] == 10
    photo = next(c for c in board["challenges"] if c["challenge_id"] == PHOTO)
    assert photo["answers"] == [
        {"team_id": w.red["id"], "result": "correct", "points": 10, "first": False}
    ]


# --- serving -----------------------------------------------------------------


def test_photo_is_served(client: TestClient) -> None:
    w = started(client)
    url = w.uploaded(w.ann, PHOTO)["photo_url"]
    r = client.get(url)
    assert r.status_code == 200
    assert r.content == JPEG
    assert r.headers["content-type"] == "image/jpeg"
    assert "immutable" in r.headers["cache-control"]
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "/photos/missing-but-well-formed-name-123.jpg",
        "/photos/short.jpg",
        "/photos/..%2Fskorbord.db",
        "/photos/abcdefghijklmnopqrstuvwxyz.exe",
    ],
)
def test_unknown_photos_404(client: TestClient, path: str) -> None:
    started(client)
    assert client.get(path).status_code == 404


def test_photos_are_not_shadowed_by_the_spa(tmp_path: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<html>INDEX</html>")
    settings = Settings(data_dir=tmp_path / "data", static_dir=static, openrouter_api_key=None)
    with TestClient(
        create_app(settings, content=CONTENT, clock=FakeClock(), judge=FakeJudge())
    ) as c:
        w = started(c)
        url = w.uploaded(w.ann, PHOTO)["photo_url"]
        assert c.get(url).content == JPEG
        assert c.get("/photos/nested/thing.jpg").status_code == 404
        assert c.get("/photos").status_code == 404
        assert "INDEX" in c.get("/photosish").text


# --- privacy -----------------------------------------------------------------


def test_photos_never_reach_other_teams_or_public_endpoints(client: TestClient) -> None:
    w = started(client)
    url = w.uploaded(w.ann, PHOTO)["photo_url"]
    name = url.removeprefix("/photos/")
    blobs = [
        client.get(f"{w.game.path}/leaderboard").text,
        client.get(w.game.path).text,
        client.get(f"/api/join/{join_code(client, w.game.id)}").text,
        client.get("/api/me/submissions", headers=bearer(w.cat)).text,
    ]
    for blob in blobs:
        assert name not in blob
    assert '"judge"' not in client.get(w.game.path).text


# --- host judging --------------------------------------------------------------


def test_photos_show_in_the_judging_log(client: TestClient) -> None:
    w = started(client)
    url = w.uploaded(w.ann, PHOTO)["photo_url"]
    (entry,) = w.log()
    assert entry["photo_url"] == url
    assert entry["answer"] is None
    assert (entry["result"], entry["decided_by"], entry["verdict"]) == ("correct", "auto", None)


def test_host_can_reject_and_restore_a_photo(client: TestClient) -> None:
    w = started(client)
    sid = w.uploaded(w.ann, PHOTO)["id"]
    rejected = w.review(sid, "rejected")
    assert (rejected["result"], rejected["decided_by"]) == ("incorrect", "host")
    assert (w.mine(w.ann)[0]["result"], w.mine(w.ann)[0]["points"]) == ("incorrect", 0)
    cleared = w.review(sid, "clear")
    assert (cleared["result"], cleared["decided_by"]) == ("correct", "auto")


HOST_JUDGED = Content(
    title="Host judged",
    rounds=(
        Round(
            id="r1",
            title="Only",
            minutes=10,
            challenges=(
                FirstCorrectChallenge(id="fc", prompt="Find red", judge="host"),
                BestByDeadlineChallenge(id="best", prompt="Best pose", judge="host"),
                QuizChallenge(reveal="now", id="q", prompt="Q?", answer="a"),
            ),
        ),
    ),
)


@pytest.fixture
def host_client(settings: Settings, clock: FakeClock) -> Iterator[TestClient]:
    app = create_app(settings, content=HOST_JUDGED, clock=clock, judge=FakeJudge())
    with TestClient(app) as c:
        yield c


def test_host_judged_photos_wait_for_the_host(host_client: TestClient) -> None:
    w = started(host_client)
    body = w.uploaded(w.ann, "fc")
    assert (body["result"], body["points"]) == ("review", 0)
    (entry,) = w.log()
    assert (entry["result"], entry["decided_by"]) == ("review", None)
    approved = w.review(body["id"], "approved")
    assert (approved["result"], approved["decided_by"]) == ("correct", "host")
    assert w.mine(w.ann)[0]["points"] == 30  # first (and only) correct photo wins the race
    assert w.uploaded(w.cat, "best")["result"] == "review"


# --- gallery -------------------------------------------------------------------


def test_gallery_is_closed_until_the_game_is_over(client: TestClient) -> None:
    w = started(client)
    w.uploaded(w.ann, PHOTO)
    r = client.get(f"{w.game.path}/gallery")
    assert r.status_code == 403
    assert r.json()["detail"] == "The gallery opens when the game is over."
    assert client.get("/api/games/nope/gallery").status_code == 404


def test_gallery_after_the_game(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    ann = w.uploaded(w.ann, PHOTO)
    client.post(
        "/api/submissions", json={"challenge_id": QUIZ, "answer": "7"}, headers=bearer(w.ann)
    )  # text answers aren't in the gallery
    clock.advance(seconds=5)
    cat = w.uploaded(w.cat, PHOTO)
    w.round_action("end")
    w.round_action("next")
    rejected = w.uploaded(w.cat, LATER_PHOTO)
    w.review(rejected["id"], "rejected")
    w.round_action("end")
    w.round_action("next")
    finale = w.uploaded(w.bob, FINALE_PHOTO)
    assert finale["points"] == 20  # double points round
    w.finish()
    gallery = client.get(f"{w.game.path}/gallery").json()
    assert gallery == {
        "challenges": [
            {
                "challenge_id": PHOTO,
                "photos": [
                    {
                        "submission_id": ann["id"],
                        "team_id": w.red["id"],
                        "photo_url": ann["photo_url"],
                        "photo_urls": [ann["photo_url"]],
                        "counted": True,
                    },
                    {
                        "submission_id": cat["id"],
                        "team_id": w.blue["id"],
                        "photo_url": cat["photo_url"],
                        "photo_urls": [cat["photo_url"]],
                        "counted": True,
                    },
                ],
            },
            {
                "challenge_id": LATER_PHOTO,
                "photos": [
                    {
                        "submission_id": rejected["id"],
                        "team_id": w.blue["id"],
                        "photo_url": rejected["photo_url"],
                        "photo_urls": [rejected["photo_url"]],
                        "counted": False,
                    }
                ],
            },
            {
                "challenge_id": FINALE_PHOTO,
                "photos": [
                    {
                        "submission_id": finale["id"],
                        "team_id": w.red["id"],
                        "photo_url": finale["photo_url"],
                        "photo_urls": [finale["photo_url"]],
                        "counted": True,
                    }
                ],
            },
        ]
    }


# --- retrying a rejected photo ---------------------------------------------------


def test_a_rejected_photo_can_be_retried_and_is_kept(client: TestClient, clock: FakeClock) -> None:
    w = started(client)
    first = w.uploaded(w.ann, PHOTO)
    assert w.upload(w.bob, PHOTO).status_code == 409  # counted: no second photo
    w.review(first["id"], "rejected")
    clock.advance(seconds=10)
    second = w.uploaded(w.bob, PHOTO)
    assert (second["result"], second["points"]) == ("correct", 10)
    assert w.mine(w.ann) == [second]  # only the latest attempt is "the" answer
    assert [e["submission_id"] for e in w.log()] == [second["id"], first["id"]]  # all kept
    board = client.get(f"{w.game.path}/leaderboard").json()
    red = next(t for t in board["teams"] if t["team_id"] == w.red["id"])
    assert red["points"] == 10
    photo = next(c for c in board["challenges"] if c["challenge_id"] == PHOTO)
    assert photo["answers"] == [
        {"team_id": w.red["id"], "result": "correct", "points": 10, "first": False}
    ]
    # clearing the old rejection doesn't make it count twice
    w.review(first["id"], "clear")
    assert client.get(f"{w.game.path}/leaderboard").json()["teams"][0]["points"] == 10
    w.finish()
    (gallery,) = client.get(f"{w.game.path}/gallery").json()["challenges"]
    assert [p["submission_id"] for p in gallery["photos"]] == [first["id"], second["id"]]


def test_answers_waiting_for_the_host_can_be_changed_until_they_count(
    host_client: TestClient,
) -> None:
    w = started(host_client)
    first = w.uploaded(w.ann, "fc")  # waiting for the host
    assert first["can_change"] is True
    second = w.uploaded(w.bob, "fc")
    w.review(second["id"], "approved")
    assert w.mine(w.ann)[0]["can_change"] is False
    assert w.upload(w.bob, "fc").status_code == 409


# --- judged by the model ---------------------------------------------------------

KEYBOARD = "warmup-photo-keyboard"  # judge "llm", with criteria


def test_llm_photo_is_checked_then_judged(client: TestClient, judge: FakeJudge) -> None:
    judge.verdict, judge.reason = "correct", "A laptop keyboard"
    w = started(client)
    body = w.uploaded(w.ann, KEYBOARD, PNG)
    assert (body["result"], body["points"]) == ("checking", 0)
    (call,) = judge.calls
    assert call == {
        "challenge": "Take a photo of a keyboard.",
        "criteria": "Any real computer keyboard counts, laptop keyboards too.",
        "photo": PNG,
        "mime": "image/png",
        "labels": [None],
    }
    (mine,) = w.mine(w.ann)
    assert (mine["result"], mine["points"]) == ("correct", 10)
    (entry,) = w.log()
    assert (entry["verdict"], entry["reason"], entry["decided_by"]) == (
        "correct",
        "A laptop keyboard",
        "model",
    )


def test_a_photo_the_model_rejects_can_be_retried(client: TestClient, judge: FakeJudge) -> None:
    w = started(client)
    first = w.uploaded(w.ann, KEYBOARD)
    assert w.mine(w.ann)[0]["result"] == "incorrect"
    judge.verdict = "correct"
    second = w.uploaded(w.bob, KEYBOARD)
    assert w.mine(w.ann)[0]["id"] == second["id"]
    assert w.mine(w.ann)[0]["result"] == "correct"
    assert w.upload(w.ann, KEYBOARD).status_code == 409  # it counts now
    # the host can still overrule the model on the rejected one (it stays superseded)
    w.review(first["id"], "approved")
    assert len(w.log()) == 2


def test_an_unsure_photo_goes_to_the_host_and_can_be_replaced(
    client: TestClient, judge: FakeJudge
) -> None:
    judge.verdict = "unsure"
    w = started(client)
    w.uploaded(w.ann, KEYBOARD)
    assert w.mine(w.ann)[0]["result"] == "review"
    assert w.upload(w.bob, KEYBOARD).status_code == 201


def test_a_missing_photo_file_goes_to_the_host(
    client: TestClient, judge: FakeJudge, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = started(client)
    monkeypatch.setattr(photos, "path_for", lambda *_: None)
    w.uploaded(w.ann, KEYBOARD)
    (entry,) = w.log()
    assert (entry["verdict"], entry["reason"], entry["result"]) == (
        "error",
        "Photo file is missing",
        "review",
    )
    assert judge.calls == []
