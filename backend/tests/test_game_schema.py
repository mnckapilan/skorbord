import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from skorbord.game import GAME
from skorbord.schema import (
    BestByDeadlineChallenge,
    FirstCorrectChallenge,
    Game,
    GuessChallenge,
    QuizChallenge,
    Round,
    Team,
)


def team(id_: str = "a", code: str = "1") -> Team:
    return Team(id=id_, name=id_.upper(), code=code, color="#112233")


def rnd(id_: str = "r1", *challenge_ids: str) -> Round:
    return Round(
        id=id_,
        title="R",
        minutes=5,
        challenges=tuple(QuizChallenge(id=c, prompt="?", answer="x") for c in challenge_ids),
    )


def test_sample_game_is_valid_and_covers_all_types() -> None:
    types = {c.type for c in GAME.challenges()}
    assert types == {"guess", "first_correct", "best_by_deadline", "quiz"}
    assert len(GAME.teams) == 3


def test_defaults() -> None:
    assert FirstCorrectChallenge(id="a", prompt="p").points_split == (3, 1)
    assert BestByDeadlineChallenge(id="a", prompt="p").rank is None
    assert QuizChallenge(id="a", prompt="p", answer="x").accepted == ()
    assert GuessChallenge(id="a", prompt="p", answer=1).points is None


def test_models_are_frozen() -> None:
    with pytest.raises(ValidationError):
        GAME.teams[0].name = "x"  # type: ignore[misc]


@pytest.mark.parametrize("bad", ["Bad", "has space", "-lead", "", "trail-", "a--b"])
def test_ids_must_be_slugs(bad: str) -> None:
    with pytest.raises(ValidationError):
        team(bad)


def test_bad_color_and_minutes() -> None:
    with pytest.raises(ValidationError):
        Team(id="a", name="A", code="1", color="red")
    with pytest.raises(ValidationError):
        Round(id="r", title="t", minutes=0, challenges=())


def test_needs_a_team() -> None:
    with pytest.raises(ValidationError, match="at least one team"):
        Game(title="g", teams=(), rounds=())


def test_duplicate_team_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate team id"):
        Game(title="g", teams=(team("a", "1"), team("a", "2")), rounds=())


def test_duplicate_team_codes() -> None:
    with pytest.raises(ValidationError, match="duplicate team code"):
        Game(title="g", teams=(team("a", "1"), team("b", "1")), rounds=())


def test_duplicate_round_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate round id"):
        Game(title="g", teams=(team(),), rounds=(rnd("r"), rnd("r")))


def test_duplicate_challenge_ids_across_rounds() -> None:
    with pytest.raises(ValidationError, match="duplicate challenge id"):
        Game(title="g", teams=(team(),), rounds=(rnd("r1", "c"), rnd("r2", "c")))


def test_discriminated_union_parses_by_type() -> None:
    r = Round.model_validate(
        {
            "id": "r",
            "title": "t",
            "minutes": 1,
            "challenges": [{"type": "guess", "id": "g", "prompt": "p", "answer": 2.5}],
        }
    )
    assert isinstance(r.challenges[0], GuessChallenge)


def test_challenge_lookup() -> None:
    assert GAME.challenge("warmup-quiz-1") is not None
    assert GAME.challenge("nope") is None


def _all_strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in [str(k), *_all_strings(v)]]
    if isinstance(node, list):
        return [s for v in node for s in _all_strings(v)]
    return [str(node)]


def test_public_view_hides_codes_and_answers() -> None:
    text = GAME.public().model_dump_json()
    data = json.loads(text)
    for t in GAME.teams:
        assert t.code not in _all_strings(data)
    keys = set(_all_strings(data))
    assert "code" not in keys
    assert "answer" not in keys
    assert "accepted" not in keys
    for c in GAME.challenges():
        if isinstance(c, QuizChallenge):
            assert c.answer not in _all_strings(data)
            for alt in c.accepted:
                assert alt not in _all_strings(data)
        if isinstance(c, GuessChallenge):
            assert "answer" not in data


def test_public_view_keeps_displayable_fields() -> None:
    pub = GAME.public()
    assert pub.title == GAME.title
    assert [t.id for t in pub.teams] == [t.id for t in GAME.teams]
    by_id = {c.id: c for r in pub.rounds for c in r.challenges}
    assert by_id["scavenger-photo-1"].points_split == (3, 1)
    assert by_id["scavenger-tower"].rank == "highest"
    assert by_id["finale-quiz-1"].points == 5
    assert pub.rounds[2].double_points is True


def test_api_game_does_not_leak(client: TestClient) -> None:
    body = client.get("/api/game").text
    for t in GAME.teams:
        assert f'"{t.code}"' not in body
    assert "answer" not in body
    assert "aisle 7" not in body
    assert "1998" not in body
