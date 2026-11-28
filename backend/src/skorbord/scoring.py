"""Pure scoring logic. Correctness and points are derived from content + stored submissions."""

import re
from collections.abc import Sequence
from typing import Any, Protocol

from skorbord.models import ChallengeResult, Leaderboard, Result, TeamAnswer, TeamScore
from skorbord.schema import Challenge, Content, QuizChallenge, Round

DEFAULT_POINTS = 1

_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)


class Row(Protocol):
    """Anything indexable by column name (sqlite3.Row, dict)."""

    def __getitem__(self, key: str, /) -> Any: ...


def normalize(text: str) -> str:
    """Casefold, turn punctuation into spaces, collapse whitespace."""
    return " ".join(_NON_WORD.sub(" ", text.casefold()).split())


def is_correct(challenge: Challenge, submission: Row) -> bool | None:
    """True/False once decided, None when the challenge type is not auto-scored."""
    if not isinstance(challenge, QuizChallenge):
        return None
    status = submission["status"]
    if status == "approved":
        return True
    if status == "rejected":
        return False
    given = normalize(submission["answer"] or "")
    return given in {normalize(a) for a in (challenge.answer, *challenge.accepted)}


def result_for(correct: bool | None) -> Result:
    if correct is None:
        return "pending"
    return "correct" if correct else "incorrect"


def points_for(rnd: Round, challenge: Challenge, correct: bool | None) -> int:
    if not correct:
        return 0
    points = DEFAULT_POINTS if challenge.points is None else challenge.points
    return points * 2 if rnd.double_points else points


def round_of(content: Content, challenge_id: str) -> Round | None:
    return next(
        (r for r in content.rounds if any(c.id == challenge_id for c in r.challenges)), None
    )


def submission_points(content: Content, submission: Row) -> tuple[Result, int]:
    """Result and points for one stored submission (unknown challenges score nothing)."""
    rnd = round_of(content, submission["challenge_id"])
    challenge = content.challenge(submission["challenge_id"])
    if rnd is None or challenge is None:
        return "pending", 0
    correct = is_correct(challenge, submission)
    return result_for(correct), points_for(rnd, challenge, correct)


def leaderboard(content: Content, teams: Sequence[Row], submissions: Sequence[Row]) -> Leaderboard:
    totals = {t["id"]: 0 for t in teams}
    answers: dict[str, list[TeamAnswer]] = {c.id: [] for c in content.challenges()}
    for s in submissions:
        if s["team_id"] not in totals or s["challenge_id"] not in answers:
            continue
        result, points = submission_points(content, s)
        totals[s["team_id"]] += points
        answers[s["challenge_id"]].append(
            TeamAnswer(team_id=s["team_id"], result=result, points=points)
        )
    ordered = sorted(teams, key=lambda t: -totals[t["id"]])  # stable: creation order on ties
    scores = [
        TeamScore(
            team_id=t["id"],
            name=t["name"],
            color=t["color"],
            points=totals[t["id"]],
            rank=1 + sum(1 for other in totals.values() if other > totals[t["id"]]),
        )
        for t in ordered
    ]
    return Leaderboard(
        teams=scores,
        challenges=[
            ChallengeResult(challenge_id=cid, answers=team_answers)
            for cid, team_answers in answers.items()
        ],
    )
