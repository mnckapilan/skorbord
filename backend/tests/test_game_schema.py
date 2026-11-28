import json
from typing import Any

import pytest
from pydantic import ValidationError

from sample_content import SAMPLE as CONTENT
from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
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
    assert types == {"guess", "first_correct", "best_by_deadline", "quiz", "item", "price_hunt"}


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
    assert FirstCorrectChallenge(id="a", prompt="p").points_split == (30, 20, 10)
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
        if isinstance(c, QuizChallenge) and isinstance(c.answer, ItemFact):
            assert c.answer.item_no not in _all_strings(data)
    assert "check" not in keys
    assert "item_no" not in keys
    assert "max_price" not in keys


def test_public_view_keeps_displayable_fields() -> None:
    pub = CONTENT.public()
    assert pub.title == CONTENT.title
    by_id = {c.id: c for r in pub.rounds for c in r.challenges}
    assert by_id["scavenger-photo-1"].points_split == (30, 20, 10)
    assert by_id["scavenger-tower"].rank == "highest"
    assert by_id["finale-quiz-1"].points == 50
    assert pub.rounds[2].double_points is True


def test_item_challenge_and_fact() -> None:
    c = ItemChallenge(id="a", prompt="p", check=ItemCheck(max_price=5))
    assert (c.type, c.kind, c.check.in_stock) == ("item", "text", True)
    q = QuizChallenge(id="b", prompt="p", answer=ItemFact(item_no="00263850", field="price"))
    content = Content(title="g", rounds=(Round(id="r", title="R", minutes=5, challenges=(c, q)),))
    assert content.item_refs() == {"00263850"}
    # Round-trips through a dump, as the app does at startup.
    assert Content.model_validate(content.model_dump()) == content
    pub = content.public().rounds[0].challenges
    assert [(x.type, x.kind) for x in pub] == [("item", "text"), ("quiz", "text")]


@pytest.mark.parametrize("bad", ["2638", "002.638.50", "abcdefgh"])
def test_item_fact_needs_eight_digits(bad: str) -> None:
    with pytest.raises(ValidationError):
        ItemFact(item_no=bad, field="price")


def test_item_check_validation() -> None:
    with pytest.raises(ValidationError, match="not a regex"):
        ItemCheck(name_pattern="(")
    with pytest.raises(ValidationError, match="min_price is above max_price"):
        ItemCheck(min_price=10, max_price=5)
    assert ItemCheck(min_price=5, max_price=5).max_price == 5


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


def test_the_real_game_is_valid_and_its_public_view_keeps_secrets() -> None:
    from skorbord.game import CONTENT as REAL

    public = REAL.public().model_dump_json()
    for c in REAL.challenges():
        for secret in (c.hint, c.solution, getattr(c, "criteria", None)):
            assert secret is None or secret not in public
    assert '"answer"' not in public
    assert "check" not in public
