import json
from typing import Any

import pytest
from pydantic import ValidationError

from skorbord.game import CONTENT
from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    QuizChallenge,
    Round,
)


def rnd(id_: str = "r1", *challenge_ids: str) -> Round:
    return Round(
        id=id_,
        title="R",
        minutes=5,
        challenges=tuple(QuizChallenge(id=c, prompt="?", answer="x") for c in challenge_ids),
    )


def test_sample_game_is_valid_and_covers_all_types() -> None:
    types = {c.type for c in CONTENT.challenges()}
    assert types == {"guess", "first_correct", "best_by_deadline", "quiz"}


def test_kinds() -> None:
    assert QuizChallenge(id="a", prompt="p", answer="x").kind == "text"
    assert GuessChallenge(id="a", prompt="p", answer=1).kind == "number"
    assert FirstCorrectChallenge(id="a", prompt="p").kind == "photo"
    assert BestByDeadlineChallenge(id="a", prompt="p", kind="number").kind == "number"
    with pytest.raises(ValidationError):
        QuizChallenge(id="a", prompt="p", answer="x", kind="photo")  # type: ignore[arg-type]
    kinds = {c.id: c.kind for r in CONTENT.public().rounds for c in r.challenges}
    assert kinds["warmup-photo-1"] == "photo"
    assert kinds["scavenger-tower"] == "number"


def test_defaults() -> None:
    assert FirstCorrectChallenge(id="a", prompt="p").points_split == (3, 1)
    assert BestByDeadlineChallenge(id="a", prompt="p").rank is None
    assert QuizChallenge(id="a", prompt="p", answer="x").accepted == ()
    assert GuessChallenge(id="a", prompt="p", answer=1).points is None


def test_models_are_frozen() -> None:
    with pytest.raises(ValidationError):
        CONTENT.title = "x"  # type: ignore[misc]


@pytest.mark.parametrize("bad", ["Bad", "has space", "-lead", "", "trail-", "a--b"])
def test_ids_must_be_slugs(bad: str) -> None:
    with pytest.raises(ValidationError):
        Round(id=bad, title="t", minutes=1, challenges=())


def test_bad_minutes() -> None:
    with pytest.raises(ValidationError):
        Round(id="r", title="t", minutes=0, challenges=())


def test_duplicate_round_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate round id"):
        Content(title="g", rounds=(rnd("r"), rnd("r")))


def test_duplicate_challenge_ids_across_rounds() -> None:
    with pytest.raises(ValidationError, match="duplicate challenge id"):
        Content(title="g", rounds=(rnd("r1", "c"), rnd("r2", "c")))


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
    assert CONTENT.challenge("warmup-quiz-1") is not None
    assert CONTENT.challenge("nope") is None


def _all_strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in [str(k), *_all_strings(v)]]
    if isinstance(node, list):
        return [s for v in node for s in _all_strings(v)]
    return [str(node)]


def test_public_view_hides_answers() -> None:
    text = CONTENT.public().model_dump_json()
    data = json.loads(text)
    keys = set(_all_strings(data))
    assert "answer" not in keys
    assert "accepted" not in keys
    for c in CONTENT.challenges():
        if isinstance(c, QuizChallenge):
            assert c.answer not in _all_strings(data)
            for alt in c.accepted:
                assert alt not in _all_strings(data)
        if isinstance(c, GuessChallenge):
            assert "answer" not in data


def test_public_view_keeps_displayable_fields() -> None:
    pub = CONTENT.public()
    assert pub.title == CONTENT.title
    by_id = {c.id: c for r in pub.rounds for c in r.challenges}
    assert by_id["scavenger-photo-1"].points_split == (3, 1)
    assert by_id["scavenger-tower"].rank == "highest"
    assert by_id["finale-quiz-1"].points == 5
    assert pub.rounds[2].double_points is True


def test_quiz_judge_defaults_and_validation() -> None:
    quiz = QuizChallenge(id="a", prompt="p", answer="x")
    assert (quiz.judge, quiz.criteria) == ("llm", None)
    assert QuizChallenge(id="a", prompt="p", answer="x", judge="exact").judge == "exact"
    with pytest.raises(ValidationError):
        QuizChallenge(id="a", prompt="p", answer="x", judge="maybe")  # type: ignore[arg-type]


def test_public_view_hides_judge_and_criteria() -> None:
    secret = "SECRET-CRITERIA-TEXT"
    content = Content(
        title="T",
        rounds=(
            Round(
                id="r",
                title="R",
                minutes=5,
                challenges=(
                    QuizChallenge(id="q", prompt="p", answer="x", criteria=secret, judge="exact"),
                ),
            ),
        ),
    )
    text = content.public().model_dump_json()
    assert secret not in text
    keys = set(_all_strings(json.loads(text)))
    assert not keys & {"criteria", "judge"}
