from typing import Any

import pytest

from skorbord.schema import (
    BestByDeadlineChallenge,
    Content,
    FirstCorrectChallenge,
    GuessChallenge,
    QuizChallenge,
    Round,
)
from skorbord.scoring import (
    DEFAULT_POINTS,
    decide,
    is_exact,
    leaderboard,
    needs_judgement,
    normalize,
    points_for,
    round_of,
    submission_points,
)

QUIZ = QuizChallenge(id="q", prompt="?", answer="Aisle 7", accepted=("7", "Seven!"))
GUESS = GuessChallenge(id="g", prompt="?", answer=3)
FIVE = QuizChallenge(id="five", prompt="?", answer="x", points=5)
STRICT = QuizChallenge(id="s", prompt="?", answer="exact", judge="exact")
SINGLE = Round(id="r1", title="One", minutes=5, challenges=(QUIZ, GUESS))
DOUBLE = Round(id="r2", title="Two", minutes=5, double_points=True, challenges=(FIVE,))
CONTENT = Content(title="T", rounds=(SINGLE, DOUBLE))


def sub(challenge_id: str, team_id: str, answer: str, status: str = "pending") -> dict[str, Any]:
    return {
        "id": f"{team_id}-{challenge_id}",
        "challenge_id": challenge_id,
        "team_id": team_id,
        "answer": answer,
        "status": status,
    }


def team(team_id: str, name: str) -> dict[str, Any]:
    return {"id": team_id, "name": name, "color": "#ffffff"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Aisle 7.", "aisle 7"),
        ("  AISLE   7  ", "aisle 7"),
        ("Aisle-7!", "aisle 7"),
        ("a_b", "a b"),
        ("Straße", "strasse"),
        ("???", ""),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def judgement(verdict: str) -> dict[str, Any]:
    return {"verdict": verdict, "reason": "r", "model": "fake-model", "retake": 0}


@pytest.mark.parametrize("answer", ["aisle 7", "AISLE 7.", "7", "seven", " Seven "])
def test_exact_match_is_correct_without_the_model(answer: str) -> None:
    assert is_exact(QUIZ, answer) is True
    assert needs_judgement(QUIZ, sub("q", "t", answer)) is False
    assert decide(QUIZ, sub("q", "t", answer), None) == ("correct", "exact")


def test_is_exact_wrong_and_empty() -> None:
    assert is_exact(QUIZ, "aisle 8") is False
    assert is_exact(QUIZ, None) is False


def test_needs_model() -> None:
    assert needs_judgement(QUIZ, sub("q", "t", "the 7th aisle")) is True
    assert needs_judgement(STRICT, sub("s", "t", "nope")) is False
    assert needs_judgement(GUESS, sub("g", "t", "3")) is False
    photo = FirstCorrectChallenge(id="p", prompt="Snap")
    assert needs_judgement(photo, {**sub("p", "t", ""), "photo_path": "x.jpg"}) is True
    assert needs_judgement(photo, {**sub("p", "t", ""), "photo_path": None}) is False
    counted = FirstCorrectChallenge(id="p", prompt="Snap", judge="none")
    assert needs_judgement(counted, {**sub("p", "t", ""), "photo_path": "x.jpg"}) is False


def test_decide_no_judgement_is_checking() -> None:
    assert decide(QUIZ, sub("q", "t", "wrong"), None) == ("checking", None)


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [
        ("correct", ("correct", "model")),
        ("incorrect", ("incorrect", "model")),
        ("unsure", ("review", None)),
        ("error", ("review", None)),
    ],
)
def test_decide_uses_the_verdict(verdict: str, expected: tuple[str, str | None]) -> None:
    assert decide(QUIZ, sub("q", "t", "wrong"), judgement(verdict)) == expected


def test_decide_exact_judge_never_uses_the_model() -> None:
    assert decide(STRICT, sub("s", "t", "other"), None) == ("incorrect", "exact")
    assert decide(STRICT, sub("s", "t", "other"), judgement("correct")) == ("incorrect", "exact")
    assert decide(STRICT, sub("s", "t", "Exact!"), None) == ("correct", "exact")


def test_decide_host_beats_model_and_exact() -> None:
    wrong_ok = sub("q", "t", "wrong", "approved")
    assert decide(QUIZ, wrong_ok, judgement("incorrect")) == ("correct", "host")
    assert decide(QUIZ, sub("q", "t", "7", "rejected"), None) == ("incorrect", "host")
    assert decide(QUIZ, sub("q", "t", "x", "approved"), judgement("unsure")) == ("correct", "host")


def test_decide_guesses_count_and_unplayable_types_are_pending() -> None:
    assert decide(GUESS, sub("g", "t", "3"), None) == ("correct", "auto")
    tower = BestByDeadlineChallenge(id="b", prompt="Tallest", kind="number", rank="highest")
    assert decide(tower, sub("b", "t", "3"), None) == ("pending", None)


def test_points_default_explicit_double_and_not_correct() -> None:
    assert points_for(SINGLE, QUIZ, "correct") == DEFAULT_POINTS == 1
    assert points_for(SINGLE, FIVE, "correct") == 5
    assert points_for(DOUBLE, FIVE, "correct") == 10
    for result in ("incorrect", "checking", "review", "pending"):
        assert points_for(DOUBLE, FIVE, result) == 0


def test_round_of_and_submission_points() -> None:
    assert round_of(CONTENT, "five") == DOUBLE
    assert round_of(CONTENT, "nope") is None
    assert submission_points(CONTENT, sub("five", "t", "x")) == ("correct", 10)
    assert submission_points(CONTENT, sub("q", "t", "nope")) == ("checking", 0)
    assert submission_points(CONTENT, sub("q", "t", "nope"), judgement("unsure")) == ("review", 0)
    assert submission_points(CONTENT, sub("q", "t", "nope"), judgement("correct")) == (
        "correct",
        1,
    )
    assert submission_points(CONTENT, sub("gone", "t", "x")) == ("pending", 0)


def test_leaderboard_totals_ties_and_scored_teams() -> None:
    teams = [team("a", "A"), team("b", "B"), team("c", "C"), team("d", "D")]
    subs = [
        sub("q", "a", "7"),
        sub("q", "b", "wrong"),
        sub("five", "c", "x"),
        sub("five", "d", "x"),
        sub("g", "a", "3"),
        sub("q", "ghost", "7"),
    ]
    judged = {"b-q": judgement("incorrect")}
    board = leaderboard(CONTENT, teams, subs, judged)
    assert [(t.team_id, t.points, t.rank) for t in board.teams] == [
        ("c", 10, 1),
        ("d", 10, 1),
        ("a", 4, 3),
        ("b", 0, 4),
    ]
    assert {
        c.challenge_id: [(a.team_id, a.result, a.points) for a in c.answers]
        for c in board.challenges
    } == {
        "q": [("a", "correct", 1), ("b", "incorrect", 0)],
        "g": [("a", "correct", 3)],  # the only guess is the closest
        "five": [("c", "correct", 10), ("d", "correct", 10)],
    }


def test_leaderboard_empty() -> None:
    board = leaderboard(CONTENT, [], [])
    assert board.teams == []
    assert [c.answers for c in board.challenges] == [[], [], []]


def test_leaderboard_ties_keep_creation_order() -> None:
    board = leaderboard(CONTENT, [team("z", "Z"), team("a", "A")], [])
    assert [(t.team_id, t.rank) for t in board.teams] == [("z", 1), ("a", 1)]


def test_decide_photo_challenge_without_a_photo_is_pending() -> None:
    photo = FirstCorrectChallenge(id="p", prompt="Snap")
    row = {**sub("p", "t", "text"), "photo_path": None}
    assert decide(photo, row, None) == ("pending", None)
