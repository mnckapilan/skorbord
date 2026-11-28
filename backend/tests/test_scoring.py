from typing import Any

import pytest
from pydantic import ValidationError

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
    race_points,
    round_of,
    score_submissions,
    submission_points,
)

QUIZ = QuizChallenge(id="q", prompt="?", answer="Aisle 7", accepted=("7", "Seven!"))
GUESS = GuessChallenge(id="g", prompt="?", answer=3)
FIFTY = QuizChallenge(id="fifty", prompt="?", answer="x", points=50)
STRICT = QuizChallenge(id="s", prompt="?", answer="exact", judge="exact")
SINGLE = Round(id="r1", title="One", minutes=5, challenges=(QUIZ, GUESS))
DOUBLE = Round(id="r2", title="Two", minutes=5, double_points=True, challenges=(FIFTY,))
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
    assert points_for(SINGLE, QUIZ, "correct") == DEFAULT_POINTS == 10
    assert points_for(SINGLE, FIFTY, "correct") == 50
    assert points_for(DOUBLE, FIFTY, "correct") == 100
    for result in ("incorrect", "checking", "review", "pending"):
        assert points_for(DOUBLE, FIFTY, result) == 0


def test_round_of_and_submission_points() -> None:
    assert round_of(CONTENT, "fifty") == DOUBLE
    assert round_of(CONTENT, "nope") is None
    assert submission_points(CONTENT, sub("fifty", "t", "x")) == ("correct", 100)
    assert submission_points(CONTENT, sub("q", "t", "nope")) == ("checking", 0)
    assert submission_points(CONTENT, sub("q", "t", "nope"), judgement("unsure")) == ("review", 0)
    assert submission_points(CONTENT, sub("q", "t", "nope"), judgement("correct")) == (
        "correct",
        10,
    )
    assert submission_points(CONTENT, sub("gone", "t", "x")) == ("pending", 0)


def test_leaderboard_totals_ties_and_scored_teams() -> None:
    teams = [team("a", "A"), team("b", "B"), team("c", "C"), team("d", "D")]
    subs = [
        sub("q", "a", "7"),
        sub("q", "b", "wrong"),
        sub("fifty", "c", "x"),
        sub("fifty", "d", "x"),
        sub("g", "a", "3"),
        sub("q", "ghost", "7"),
    ]
    judged = {"b-q": judgement("incorrect")}
    board = leaderboard(CONTENT, teams, subs, judged)
    assert [(t.team_id, t.points, t.rank) for t in board.teams] == [
        ("c", 100, 1),
        ("d", 100, 1),
        ("a", 40, 3),
        ("b", 0, 4),
    ]
    assert {
        c.challenge_id: [(a.team_id, a.result, a.points) for a in c.answers]
        for c in board.challenges
    } == {
        "q": [("a", "correct", 10), ("b", "incorrect", 0)],
        "g": [("a", "correct", 30)],  # the only guess is the closest
        "fifty": [("c", "correct", 100), ("d", "correct", 100)],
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


# --- races: points by finishing order ---------------------------------------------------------


def _at(team_id: str, created_at: str) -> dict[str, Any]:
    return {"team_id": team_id, "created_at": created_at}


def test_race_points_follow_finishing_order() -> None:
    places = (30, 20, 10)
    first, second, third, fourth = (_at(t, f"2026-11-28T10:0{i}") for i, t in enumerate("abcd"))
    # Order of the list doesn't matter, only the server time of each correct submission.
    assert race_points(places, [third, first, fourth, second]) == [10, 30, 10, 20]
    # Teams past the last place get the last place's points.
    assert race_points((50, 30, 20), [first, second, third, fourth]) == [50, 30, 20, 20]


def test_race_ties_share_the_better_place() -> None:
    a, b = _at("a", "2026-11-28T10:00"), _at("b", "2026-11-28T10:00")
    c = _at("c", "2026-11-28T10:01")
    assert race_points((30, 20, 10), [a, b, c]) == [30, 30, 10]  # c is third, not second


def test_a_single_place_gives_every_correct_team_the_same() -> None:
    entries = [_at(t, f"2026-11-28T10:0{i}") for i, t in enumerate("abc")]
    assert race_points((10,), entries) == [10, 10, 10]


def test_races_on_the_leaderboard_double_and_skip_wrong_answers() -> None:
    race = FirstCorrectChallenge(id="race", prompt="Snap", judge="none")
    content = Content(
        title="T",
        rounds=(Round(id="r", title="R", minutes=5, double_points=True, challenges=(race,)),),
    )

    def photo(team_id: str, minute: int, status: str = "pending") -> dict[str, Any]:
        return {
            **sub("race", team_id, "", status),
            "photo_path": f"{team_id}.jpg",
            "created_at": f"2026-11-28T10:0{minute}",
        }

    # b was earliest but rejected: it doesn't take a place.
    subs = [photo("b", 0, "rejected"), photo("a", 1), photo("c", 2), photo("d", 3)]
    scores = score_submissions(content, subs)
    assert [scores[s["id"]] for s in subs] == [
        ("incorrect", 0),
        ("correct", 60),
        ("correct", 40),
        ("correct", 20),
    ]


@pytest.mark.parametrize("split", [(), (10, 20), (30, -10), (-1,)])
def test_points_split_must_be_places(split: tuple[int, ...]) -> None:
    with pytest.raises(ValidationError):
        FirstCorrectChallenge(id="a", prompt="p", points_split=split)


def test_the_board_marks_who_is_first_in_a_race() -> None:
    race = FirstCorrectChallenge(id="race", prompt="Snap", judge="none")
    flat = FirstCorrectChallenge(id="flat", prompt="Selfie", judge="none", points_split=(10,))
    content = Content(
        title="T", rounds=(Round(id="r", title="R", minutes=5, challenges=(race, flat, QUIZ)),)
    )
    teams = [{"id": t, "name": t, "color": "#000000"} for t in "abcd"]

    def photo(cid: str, team_id: str, minute: int, status: str = "pending") -> dict[str, Any]:
        return {
            **sub(cid, team_id, "", status),
            "photo_path": f"{team_id}.jpg",
            "created_at": f"2026-11-28T10:0{minute}",
        }

    def firsts(subs: list[dict[str, Any]], hidden: frozenset[str] = frozenset()) -> set[str]:
        board = leaderboard(content, teams, subs, hidden=hidden)
        return {
            f"{c.challenge_id}:{a.team_id}" for c in board.challenges for a in c.answers if a.first
        }

    # b was earliest but rejected; a and c tie for first; a flat race and a quiz have nobody.
    subs = [
        photo("race", "b", 0, "rejected"),
        photo("race", "a", 1),
        photo("race", "c", 1),
        photo("race", "d", 2),
        photo("flat", "a", 0),
        {**sub("q", "a", "Aisle 7"), "created_at": "2026-11-28T10:00"},
    ]
    assert firsts(subs) == {"race:a", "race:c"}
    assert firsts([photo("race", "b", 0, "rejected")]) == set()  # nobody right yet
    assert firsts(subs, hidden=frozenset({"race"})) == set()  # results not shown yet
