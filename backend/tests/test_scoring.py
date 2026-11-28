from typing import Any

import pytest

from skorbord.schema import Content, GuessChallenge, QuizChallenge, Round
from skorbord.scoring import (
    DEFAULT_POINTS,
    is_correct,
    leaderboard,
    normalize,
    points_for,
    result_for,
    round_of,
    submission_points,
)

QUIZ = QuizChallenge(id="q", prompt="?", answer="Aisle 7", accepted=("7", "Seven!"))
GUESS = GuessChallenge(id="g", prompt="?", answer=3)
FIVE = QuizChallenge(id="five", prompt="?", answer="x", points=5)
SINGLE = Round(id="r1", title="One", minutes=5, challenges=(QUIZ, GUESS))
DOUBLE = Round(id="r2", title="Two", minutes=5, double_points=True, challenges=(FIVE,))
CONTENT = Content(title="T", rounds=(SINGLE, DOUBLE))


def sub(challenge_id: str, team_id: str, answer: str, status: str = "pending") -> dict[str, Any]:
    return {"challenge_id": challenge_id, "team_id": team_id, "answer": answer, "status": status}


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


@pytest.mark.parametrize("answer", ["aisle 7", "AISLE 7.", "7", "seven", " Seven "])
def test_is_correct_accepts_answer_and_alternates(answer: str) -> None:
    assert is_correct(QUIZ, sub("q", "t", answer)) is True


def test_is_correct_wrong_and_empty() -> None:
    assert is_correct(QUIZ, sub("q", "t", "aisle 8")) is False
    assert is_correct(QUIZ, {"status": "pending", "answer": None}) is False


def test_is_correct_status_overrides() -> None:
    assert is_correct(QUIZ, sub("q", "t", "wrong", "approved")) is True
    assert is_correct(QUIZ, sub("q", "t", "7", "rejected")) is False


def test_is_correct_none_for_non_quiz() -> None:
    assert is_correct(GUESS, sub("g", "t", "3")) is None


def test_result_for() -> None:
    assert [result_for(True), result_for(False), result_for(None)] == [
        "correct",
        "incorrect",
        "pending",
    ]


def test_points_default_explicit_double_and_incorrect() -> None:
    assert points_for(SINGLE, QUIZ, True) == DEFAULT_POINTS == 1
    assert points_for(SINGLE, FIVE, True) == 5
    assert points_for(DOUBLE, FIVE, True) == 10
    assert points_for(DOUBLE, FIVE, False) == 0
    assert points_for(SINGLE, GUESS, None) == 0


def test_round_of_and_submission_points() -> None:
    assert round_of(CONTENT, "five") == DOUBLE
    assert round_of(CONTENT, "nope") is None
    assert submission_points(CONTENT, sub("five", "t", "x")) == ("correct", 10)
    assert submission_points(CONTENT, sub("q", "t", "nope")) == ("incorrect", 0)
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
    board = leaderboard(CONTENT, teams, subs)
    assert [(t.team_id, t.points, t.rank) for t in board.teams] == [
        ("c", 10, 1),
        ("d", 10, 1),
        ("a", 1, 3),
        ("b", 0, 4),
    ]
    assert {
        c.challenge_id: [(a.team_id, a.result, a.points) for a in c.answers]
        for c in board.challenges
    } == {
        "q": [("a", "correct", 1), ("b", "incorrect", 0)],
        "g": [("a", "pending", 0)],
        "five": [("c", "correct", 10), ("d", "correct", 10)],
    }


def test_leaderboard_empty() -> None:
    board = leaderboard(CONTENT, [], [])
    assert board.teams == []
    assert [c.answers for c in board.challenges] == [[], [], []]


def test_leaderboard_ties_keep_creation_order() -> None:
    board = leaderboard(CONTENT, [team("z", "Z"), team("a", "A")], [])
    assert [(t.team_id, t.rank) for t in board.teams] == [("z", 1), ("a", 1)]
