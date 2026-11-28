"""Pure scoring logic. Correctness and points are derived from content + stored submissions."""

import re
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from skorbord.models import (
    ChallengeResult,
    DecidedBy,
    Leaderboard,
    Result,
    TeamAnswer,
    TeamScore,
)
from skorbord.schema import Challenge, Content, QuizChallenge, Round, takes_photo

DEFAULT_POINTS = 1

_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)


class Row(Protocol):
    """Anything indexable by column name (sqlite3.Row, dict)."""

    def __getitem__(self, key: str, /) -> Any: ...


def normalize(text: str) -> str:
    """Casefold, turn punctuation into spaces, collapse whitespace."""
    return " ".join(_NON_WORD.sub(" ", text.casefold()).split())


def is_exact(challenge: QuizChallenge, answer: str | None) -> bool:
    """Whether the answer equals the expected one (or an alternate) after normalizing."""
    return normalize(answer or "") in {
        normalize(a) for a in (challenge.answer, *challenge.accepted)
    }


def needs_model(challenge: Challenge, submission: Row) -> bool:
    """Whether the model must judge this: a non-exact quiz answer or a photo, with an llm judge."""
    if takes_photo(challenge):
        return challenge.judge == "llm" and bool(submission["photo_path"])
    return isinstance(challenge, QuizChallenge) and (
        challenge.judge == "llm" and not is_exact(challenge, submission["answer"])
    )


def _model_result(judgement: Row | None) -> tuple[Result, DecidedBy | None]:
    if judgement is None:
        return "checking", None
    match judgement["verdict"]:
        case "correct":
            return "correct", "model"
        case "incorrect":
            return "incorrect", "model"
        case _:
            return "review", None


def decide(
    challenge: Challenge, submission: Row, judgement: Row | None
) -> tuple[Result, DecidedBy | None]:
    """Result and who decided it. Host > exact match > model verdict; else checking/review.

    Photos: host > the challenge's `judge` ("llm": the model's verdict, "none": counts on
    upload, "host": waits for the host).
    """
    status = submission["status"]
    if takes_photo(challenge) and submission["photo_path"]:
        if status == "approved":
            return "correct", "host"
        if status == "rejected":
            return "incorrect", "host"
        if challenge.judge == "llm":
            return _model_result(judgement)
        return ("correct", "auto") if challenge.judge == "none" else ("review", None)
    if not isinstance(challenge, QuizChallenge):
        return "pending", None
    if status == "approved":
        return "correct", "host"
    if status == "rejected":
        return "incorrect", "host"
    if is_exact(challenge, submission["answer"]):
        return "correct", "exact"
    if challenge.judge == "exact":
        return "incorrect", "exact"
    return _model_result(judgement)


def points_for(rnd: Round, challenge: Challenge, result: Result) -> int:
    """Only a correct result scores; checking and review score nothing until decided."""
    if result != "correct":
        return 0
    points = DEFAULT_POINTS if challenge.points is None else challenge.points
    return points * 2 if rnd.double_points else points


def round_of(content: Content, challenge_id: str) -> Round | None:
    return next(
        (r for r in content.rounds if any(c.id == challenge_id for c in r.challenges)), None
    )


def submission_points(
    content: Content, submission: Row, judgement: Row | None = None
) -> tuple[Result, int]:
    """Result and points for one stored submission (unknown challenges score nothing)."""
    rnd = round_of(content, submission["challenge_id"])
    challenge = content.challenge(submission["challenge_id"])
    if rnd is None or challenge is None:
        return "pending", 0
    result, _ = decide(challenge, submission, judgement)
    return result, points_for(rnd, challenge, result)


def latest_only[R: Row](submissions: Sequence[R]) -> list[R]:
    """Each team's latest submission per challenge, keeping submission order.

    A rejected photo can be retried; the retry replaces it for scoring. Every attempt stays
    stored (the host's log and the gallery still show them).
    """
    seen: set[tuple[str, str]] = set()
    kept: list[R] = []
    for s in reversed(submissions):
        key = (s["team_id"], s["challenge_id"])
        if key not in seen:
            seen.add(key)
            kept.append(s)
    return kept[::-1]


def can_retry(challenge: Challenge, latest: Row, judgement: Row | None) -> bool:
    """Text answers are final; a photo the host or the model rejected can be replaced."""
    return takes_photo(challenge) and decide(challenge, latest, judgement)[0] == "incorrect"


def leaderboard(
    content: Content,
    teams: Sequence[Row],
    submissions: Sequence[Row],
    judgements: Mapping[str, Row] | None = None,
) -> Leaderboard:
    totals = {t["id"]: 0 for t in teams}
    answers: dict[str, list[TeamAnswer]] = {c.id: [] for c in content.challenges()}
    for s in latest_only(submissions):
        if s["team_id"] not in totals or s["challenge_id"] not in answers:
            continue
        result, points = submission_points(content, s, (judgements or {}).get(s["id"]))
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
