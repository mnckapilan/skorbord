import json
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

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
from skorbord import db, repo
from skorbord.app import create_app
from skorbord.catalogue import CatalogueStore
from skorbord.events import Broker
from skorbord.guard import Budget
from skorbord.judge import NullJudge, OpenRouterJudge
from skorbord.judging import judge_submission, recover_unjudged
from skorbord.schema import Content, QuizChallenge, Round
from skorbord.settings import Settings

# No catalogue file: judging works without one.
NO_CATALOGUE = CatalogueStore(Path("/nonexistent/ikea.db"))

QUIZ = "warmup-quiz-1"  # answer "aisle 7", accepted "7" and "seven"
OTHER = "warmup-quiz-2"  # answer "red"
TOWER = "scavenger-tower"  # best_by_deadline number: not playable
BUDGET = Budget(1000, 1000, FakeClock())

CUSTOM = Content(
    title="Custom",
    rounds=(
        Round(
            id="r1",
            title="One",
            minutes=10,
            challenges=(
                QuizChallenge(
                    reveal="now", id="strict", prompt="Strict?", answer="Cobalt", judge="exact"
                ),
                QuizChallenge(
                    reveal="now",
                    id="fuzzy",
                    prompt="Fuzzy?",
                    answer="aisle 7",
                    criteria="the aisle number matters; SECRET-CRITERIA",
                ),
            ),
        ),
    ),
)


class World:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.game: GameCtx = create_game(client)
        self.red = add_team(client, self.game, "Reds")
        self.blue = add_team(client, self.game, "Blues")
        self.ann = join(client, self.red, "Ann")
        self.cat = join(client, self.blue, "Cat")
        r = client.post(f"{self.game.path}/rounds/next", headers=self.game.admin)
        assert r.status_code == 200

    def submit(self, who: dict[str, Any], challenge_id: str, answer: str) -> dict[str, Any]:
        r = self.client.post(
            "/api/submissions",
            json={"challenge_id": challenge_id, "answer": answer},
            headers=bearer(who),
        )
        assert r.status_code == 201, r.text
        body: dict[str, Any] = r.json()
        return body

    def mine(self, who: dict[str, Any]) -> list[dict[str, Any]]:
        r = self.client.get("/api/me/submissions", headers=bearer(who))
        mine: list[dict[str, Any]] = r.json()
        return mine

    def log(self) -> list[dict[str, Any]]:
        r = self.client.get(f"{self.game.path}/judging", headers=self.game.admin)
        assert r.status_code == 200, r.text
        log: list[dict[str, Any]] = r.json()
        return log

    def review(self, submission_id: str, decision: str) -> Any:
        return self.client.post(
            f"{self.game.path}/submissions/{submission_id}/review",
            json={"decision": decision},
            headers=self.game.admin,
        )

    def points(self, name: str) -> int:
        board = self.client.get(f"{self.game.path}/leaderboard").json()
        return int(next(t["points"] for t in board["teams"] if t["name"] == name))


# --- background judging ------------------------------------------------------


def test_submit_returns_checking_then_the_verdict_lands(
    client: TestClient, judge: FakeJudge
) -> None:
    judge.verdict = "correct"
    w = World(client)
    queue = client.app.state.broker.subscribe()  # type: ignore[attr-defined]
    body = w.submit(w.ann, QUIZ, "the 7th aisle")
    assert (body["result"], body["points"]) == ("checking", 0)
    assert not queue.empty()
    (mine,) = w.mine(w.ann)
    assert (mine["result"], mine["points"]) == ("correct", 10)
    assert w.points("Reds") == 10
    assert len(judge.calls) == 1
    assert judge.calls[0]["answer"] == "the 7th aisle"
    assert judge.calls[0]["expected"] == "aisle 7"
    assert judge.calls[0]["accepted"] == ("7", "seven")


def test_judging_publishes_when_the_verdict_is_stored(client: TestClient) -> None:
    w = World(client)
    broker = client.app.state.broker  # type: ignore[attr-defined]
    pings: list[int] = []
    original = broker.publish

    def counting(message: str = "changed") -> None:
        pings.append(1)
        original(message)

    broker.publish = counting
    w.submit(w.ann, QUIZ, "wrong")
    assert len(pings) == 2  # the submission itself, then the verdict


def test_model_incorrect_scores_nothing(client: TestClient, judge: FakeJudge) -> None:
    judge.verdict = "incorrect"
    w = World(client)
    w.submit(w.ann, QUIZ, "aisle 9")
    (mine,) = w.mine(w.ann)
    assert (mine["result"], mine["points"]) == ("incorrect", 0)


@pytest.mark.parametrize("verdict", ["unsure", "error"])
def test_unsure_and_error_go_to_the_host(
    client: TestClient, judge: FakeJudge, verdict: Any
) -> None:
    judge.verdict = verdict
    w = World(client)
    w.submit(w.ann, QUIZ, "maybe aisle 6 or 7")
    (mine,) = w.mine(w.ann)
    assert (mine["result"], mine["points"]) == ("review", 0)
    assert w.points("Reds") == 0
    (entry,) = w.log()
    assert (entry["result"], entry["verdict"], entry["decided_by"]) == ("review", verdict, None)


def test_a_crashing_judge_sends_the_answer_to_the_host(
    client: TestClient, judge: FakeJudge, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(**_: Any) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(judge, "judge_text", boom)
    w = World(client)
    w.submit(w.ann, QUIZ, "something odd")
    (entry,) = w.log()
    assert (entry["result"], entry["verdict"], entry["reason"]) == (
        "review",
        "error",
        "Judge crashed",
    )


def test_exact_match_never_calls_the_model(client: TestClient, judge: FakeJudge) -> None:
    w = World(client)
    body = w.submit(w.ann, QUIZ, "  Seven! ")
    assert (body["result"], body["points"]) == ("correct", 10)
    assert judge.calls == []
    (entry,) = w.log()
    assert (entry["result"], entry["verdict"], entry["reason"]) == ("correct", None, None)
    assert entry["decided_by"] == "exact"


def test_judge_exact_challenges_never_call_the_model(
    settings: Settings, clock: FakeClock, judge: FakeJudge
) -> None:
    with TestClient(create_app(settings, content=CUSTOM, clock=clock, judge=judge)) as client:
        w = World(client)
        body = w.submit(w.ann, "strict", "red")
        assert (body["result"], body["points"]) == ("incorrect", 0)
        assert w.submit(w.cat, "strict", "COBALT.")["result"] == "correct"
        assert judge.calls == []
        by_team = {e["team_id"]: e["decided_by"] for e in w.log()}
        assert set(by_team.values()) == {"exact"}


def test_criteria_reaches_the_judge(settings: Settings, clock: FakeClock, judge: FakeJudge) -> None:
    with TestClient(create_app(settings, content=CUSTOM, clock=clock, judge=judge)) as client:
        w = World(client)
        w.submit(w.ann, "fuzzy", "the seventh aisle")
        assert judge.calls[0]["criteria"] == "the aisle number matters; SECRET-CRITERIA"


# --- host override -----------------------------------------------------------


def test_host_override_beats_the_model_and_clear_restores_it(
    client: TestClient, judge: FakeJudge
) -> None:
    judge.verdict = "incorrect"
    w = World(client)
    w.submit(w.ann, QUIZ, "close enough")
    sid = w.log()[0]["submission_id"]
    queue = client.app.state.broker.subscribe()  # type: ignore[attr-defined]

    r = w.review(sid, "approved")
    assert r.status_code == 200
    assert not queue.empty()
    entry = r.json()
    assert (entry["result"], entry["decided_by"], entry["verdict"]) == (
        "correct",
        "host",
        "incorrect",
    )
    assert w.points("Reds") == 10
    assert w.mine(w.ann)[0]["result"] == "correct"

    r = w.review(sid, "rejected")
    assert (r.json()["result"], r.json()["decided_by"]) == ("incorrect", "host")
    assert w.points("Reds") == 0

    r = w.review(sid, "clear")
    assert (r.json()["result"], r.json()["decided_by"]) == ("incorrect", "model")
    assert w.log()[0]["decided_by"] == "model"


def test_host_can_settle_a_review_item(client: TestClient, judge: FakeJudge) -> None:
    judge.verdict = "unsure"
    w = World(client)
    w.submit(w.ann, QUIZ, "hmm")
    sid = w.log()[0]["submission_id"]
    assert w.review(sid, "approved").json()["result"] == "correct"
    assert w.review(sid, "clear").json()["result"] == "review"


def test_clear_on_an_exact_match_restores_it(client: TestClient) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "7")
    sid = w.log()[0]["submission_id"]
    assert w.review(sid, "rejected").json()["result"] == "incorrect"
    cleared = w.review(sid, "clear").json()
    assert (cleared["result"], cleared["decided_by"]) == ("correct", "exact")


def test_review_unknown_or_other_game_submission_is_404(client: TestClient) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "x")
    sid = w.log()[0]["submission_id"]
    other = create_game(client)
    assert w.review("nope", "approved").status_code == 404
    r = client.post(
        f"{other.path}/submissions/{sid}/review",
        json={"decision": "approved"},
        headers=other.admin,
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Submission not found."


def test_review_rejects_a_bad_decision(client: TestClient) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "x")
    sid = w.log()[0]["submission_id"]
    assert w.review(sid, "maybe").status_code == 422


def test_review_of_a_non_text_submission_is_404(client: TestClient) -> None:
    w = World(client)
    conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
    row = repo.insert_submission(
        conn, w.game.id, w.ann["player_id"], w.red["id"], "scavenger-tower", "42", FakeClock()()
    )
    assert w.review(row["id"], "approved").status_code == 404
    assert w.log() == []


# --- the log -----------------------------------------------------------------


def test_log_is_newest_first_with_all_fields(client: TestClient, clock: FakeClock) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "first guess")
    clock.advance(seconds=30)
    w.submit(w.cat, QUIZ, "7")
    first, second = w.log()
    assert (second["answer"], second["player_name"], second["team_id"]) == (
        "first guess",
        "Ann",
        w.red["id"],
    )
    assert first["answer"] == "7"
    assert first["created_at"] == "2026-06-01T12:00:30Z"
    assert second["reason"] == "Fake reason"
    assert second["challenge_id"] == QUIZ
    assert set(second) == {
        "submission_id",
        "challenge_id",
        "team_id",
        "player_name",
        "answer",
        "photo_url",
        "photo_urls",
        "result",
        "verdict",
        "reason",
        "source",
        "decided_by",
        "item",
        "price_gbp",
        "value",
        "created_at",
    }


def test_log_only_has_this_games_answers(client: TestClient) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "mine")
    other = create_game(client)
    r = client.get(f"{other.path}/judging", headers=other.admin)
    assert r.json() == []


# --- auth --------------------------------------------------------------------


def test_new_routes_need_admin_auth(client: TestClient) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "x")
    sid = w.log()[0]["submission_id"]
    for method, url in (
        ("get", f"{w.game.path}/judging"),
        ("post", f"{w.game.path}/submissions/{sid}/review"),
    ):
        kwargs: dict[str, Any] = {"json": {"decision": "approved"}} if method == "post" else {}
        assert getattr(client, method)(url, **kwargs).status_code == 403
        bad = {"X-Admin-Token": "wrong"}
        assert getattr(client, method)(url, headers=bad, **kwargs).status_code == 403
        player = bearer(w.ann)
        assert getattr(client, method)(url, headers=player, **kwargs).status_code == 403
    assert client.get("/api/games/nope/judging", headers=w.game.admin).status_code == 404
    assert w.mine(w.ann)[0]["result"] == "incorrect"  # nothing changed


def test_global_admin_key_can_review(client: TestClient, settings: Settings) -> None:
    w = World(client)
    w.submit(w.ann, QUIZ, "x")
    key = {"X-Admin-Token": settings.admin_key.get_secret_value()}
    r = client.get(f"{w.game.path}/judging", headers=key)
    assert r.status_code == 200


# --- leaks -------------------------------------------------------------------


def test_judging_details_never_reach_players_or_public_endpoints(
    settings: Settings, clock: FakeClock
) -> None:
    judge = FakeJudge("unsure", "PRIVATE-REASON-XYZ")
    with TestClient(create_app(settings, content=CUSTOM, clock=clock, judge=judge)) as client:
        w = World(client)
        w.submit(w.ann, "fuzzy", "totally fuzzy guess")
        w.submit(w.cat, "strict", "wrong")
        sid = w.log()[0]["submission_id"]
        w.review(sid, "rejected")
        public = [
            client.get(f"{w.game.path}/leaderboard").text,
            client.get(w.game.path).text,
            client.get(f"/api/join/{join_code(client, w.game.id)}").text,
        ]
        player = [
            client.get("/api/me/submissions", headers=bearer(w.ann)).text,
            client.get("/api/me", headers=bearer(w.ann)).text,
        ]
        secrets = ["PRIVATE-REASON-XYZ", "SECRET-CRITERIA", "criteria", "aisle 7", "Cobalt"]
        for blob in (*public, *player):
            for secret in secrets:
                assert secret not in blob
            assert "verdict" not in blob
            assert "reason" not in blob
            assert "decided_by" not in blob
        mine = json.loads(player[0])[0]
        assert set(mine) == {
            "id",
            "challenge_id",
            "answer",
            "photo_url",
            "photo_urls",
            "player_id",
            "can_change",
            "attempts",
            "player_name",
            "result",
            "points",
            "found",  # your own team's item (only for answers that name one)
            "created_at",
        }
        assert mine["found"] is None
        # the other team's answer text never reaches the leaderboard either
        assert "totally fuzzy guess" not in public[0]


# --- recovery ----------------------------------------------------------------


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "r.db")
    db.migrate(c)
    yield c
    c.close()


def seed(conn: sqlite3.Connection, answers: dict[str, tuple[str, str, str]]) -> None:
    now = FakeClock()()
    repo.create_game(conn, "G", now)
    game_id = conn.execute("SELECT id FROM games").fetchone()["id"]
    team = repo.insert_team(conn, game_id, "T", "#ffffff", now)
    for i, (name, (challenge_id, answer, status)) in enumerate(answers.items()):
        player = repo.insert_player(conn, game_id, team["id"], name, now)
        row = repo.insert_submission(
            conn, game_id, player["id"], team["id"], challenge_id, answer, now
        )
        conn.execute(
            "UPDATE submissions SET id = ?, status = ? WHERE id = ?", (f"s{i}", status, row["id"])
        )


async def test_recover_unjudged_judges_only_what_is_missing(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    seed(
        conn,
        {
            "a": (QUIZ, "the 7th aisle", "pending"),  # needs a verdict
            "b": (QUIZ, "7", "pending"),  # exact match: no model
            "c": (QUIZ, "nope", "approved"),  # host already decided
            "d": (QUIZ, "already", "pending"),  # already judged
            "e": ("gone", "whatever", "pending"),  # unknown challenge
            "f": (TOWER, "3", "pending"),  # not playable
        },
    )
    # a photo left unjudged: judged from its file on disk
    (tmp_path / "abcdefghijklmnopqrstuvwx.jpg").write_bytes(b"\xff\xd8\xffphoto")
    player = conn.execute("SELECT * FROM players LIMIT 1").fetchone()
    repo.insert_submission(
        conn,
        player["game_id"],
        player["id"],
        player["team_id"],
        "warmup-photo-keyboard",
        None,
        FakeClock()(),
        "abcdefghijklmnopqrstuvwx.jpg",
    )
    now = FakeClock()()
    repo.insert_judgement(conn, "s3", "correct", "earlier", "old-model", now)
    judge = FakeJudge("correct", "Recovered")
    broker = Broker()
    queue = broker.subscribe()
    await recover_unjudged(
        conn, judge, broker, CONTENT, tmp_path, CatalogueStore(tmp_path / "none.db"), BUDGET, now
    )
    assert [c.get("answer") for c in judge.calls] == ["the 7th aisle", None]
    assert judge.calls[1]["photo"] == b"\xff\xd8\xffphoto"
    assert judge.calls[1]["mime"] == "image/jpeg"
    row = repo.get_judgement(conn, "s0")
    assert row is not None
    assert (row["verdict"], row["reason"], row["model"]) == ("correct", "Recovered", "fake-model")
    assert repo.get_judgement(conn, "s3")["reason"] == "earlier"  # type: ignore[index]
    assert not queue.empty()
    # running it again finds nothing left to judge except the ones that never qualify
    judge.calls.clear()
    await recover_unjudged(
        conn, judge, broker, CONTENT, tmp_path, CatalogueStore(tmp_path / "none.db"), BUDGET, now
    )
    assert judge.calls == []


async def test_judge_submission_ignores_unknown_ids(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    judge = FakeJudge()
    await judge_submission(
        conn,
        judge,
        Broker(),
        CONTENT,
        tmp_path,
        CatalogueStore(tmp_path / "x"),
        BUDGET,
        "missing",
        FakeClock()(),
    )
    assert judge.calls == []


def test_startup_recovers_answers_left_unjudged(
    settings: Settings, clock: FakeClock, judge: FakeJudge
) -> None:
    judge.verdict = "correct"
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as client:
        w = World(client)
        # Simulate a crash mid-judging: a stored answer with no verdict.
        conn: sqlite3.Connection = client.app.state.db  # type: ignore[attr-defined]
        repo.insert_submission(
            conn, w.game.id, w.ann["player_id"], w.red["id"], QUIZ, "the 7th aisle", clock()
        )
    judge.calls.clear()
    with TestClient(create_app(settings, content=CONTENT, clock=clock, judge=judge)) as client:
        conn = client.app.state.db  # type: ignore[attr-defined]
        client.get("/api/health")
        for _ in range(100):  # the recovery task runs on the app's loop; give it a moment
            if conn.execute("SELECT count(*) FROM judgements").fetchone()[0]:
                break
            time.sleep(0.01)
    assert [c["answer"] for c in judge.calls] == ["the 7th aisle"]


# --- wiring ------------------------------------------------------------------


def test_default_judge_is_null_without_a_key(settings: Settings) -> None:
    with TestClient(create_app(settings, content=CONTENT)) as client:
        assert isinstance(client.app.state.judge, NullJudge)  # type: ignore[attr-defined]


def test_default_judge_is_openrouter_with_a_key(settings: Settings) -> None:
    keyed = settings.model_copy(
        update={
            "openrouter_api_key": SecretStr("sk-test"),
            "judge_model": "some/model",
            "judge_timeout_seconds": 3,
        }
    )
    app: FastAPI = create_app(keyed, content=CONTENT)
    with TestClient(app) as client:
        judge = client.app.state.judge  # type: ignore[attr-defined]
        assert isinstance(judge, OpenRouterJudge)
        assert judge.model == "some/model"
        assert "sk-test" not in repr(judge)


def test_null_judge_sends_non_exact_answers_to_the_host(
    settings: Settings, clock: FakeClock
) -> None:
    with TestClient(create_app(settings, content=CONTENT, clock=clock)) as client:
        w = World(client)
        w.submit(w.ann, QUIZ, "the 7th aisle")
        assert w.mine(w.ann)[0]["result"] == "review"
        assert w.log()[0]["reason"] == "No judge configured"


def test_settings_defaults_and_secret_handling() -> None:
    s = Settings(openrouter_api_key=SecretStr("sk-secret"))
    assert s.judge_model == "deepseek/deepseek-v4.1-flash-1017"
    assert s.judge_timeout_seconds == 15
    assert (s.judge_calls_per_game, s.judge_calls_per_hour) == (300, 600)
    assert "sk-secret" not in repr(s)
    assert "sk-secret" not in s.model_dump_json()
