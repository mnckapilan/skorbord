"""Map database rows to API models. Only admin views ever include invite codes."""

import sqlite3
from datetime import datetime

from skorbord import repo, scoring
from skorbord.clock import derive_clock, from_iso
from skorbord.models import (
    AdminTeam,
    Clock,
    GameView,
    JudgedAnswer,
    Leaderboard,
    MySubmission,
    PlayerView,
    TeamSummary,
    TeamView,
)
from skorbord.schema import Content, QuizChallenge


def load_clock(conn: sqlite3.Connection, content: Content, game_id: str, now: datetime) -> Clock:
    return derive_clock(content, repo.get_state(conn, game_id), now)


def _players_by_team(conn: sqlite3.Connection, game_id: str) -> dict[str, list[PlayerView]]:
    grouped: dict[str, list[PlayerView]] = {}
    for p in repo.list_players(conn, game_id):
        grouped.setdefault(p["team_id"], []).append(PlayerView(id=p["id"], name=p["name"]))
    return grouped


def team_summary(team: sqlite3.Row) -> TeamSummary:
    return TeamSummary(id=team["id"], name=team["name"], color=team["color"])


def admin_team(conn: sqlite3.Connection, team: sqlite3.Row) -> AdminTeam:
    players = _players_by_team(conn, team["game_id"]).get(team["id"], [])
    return AdminTeam(
        **team_summary(team).model_dump(), invite_code=team["invite_code"], players=players
    )


def admin_teams(conn: sqlite3.Connection, game_id: str) -> list[AdminTeam]:
    players = _players_by_team(conn, game_id)
    return [
        AdminTeam(
            **team_summary(t).model_dump(),
            invite_code=t["invite_code"],
            players=players.get(t["id"], []),
        )
        for t in repo.list_teams(conn, game_id)
    ]


def game_view(
    conn: sqlite3.Connection, content: Content, game: sqlite3.Row, now: datetime
) -> GameView:
    players = _players_by_team(conn, game["id"])
    return GameView(
        id=game["id"],
        title=game["title"],
        rounds=content.public().rounds,
        teams=[
            TeamView(**team_summary(t).model_dump(), players=players.get(t["id"], []))
            for t in repo.list_teams(conn, game["id"])
        ],
        clock=load_clock(conn, content, game["id"], now),
    )


def my_submission(conn: sqlite3.Connection, content: Content, row: sqlite3.Row) -> MySubmission:
    result, points = scoring.submission_points(content, row, repo.get_judgement(conn, row["id"]))
    return MySubmission(
        id=row["id"],
        challenge_id=row["challenge_id"],
        answer=row["answer"],
        player_id=row["player_id"],
        player_name=row["player_name"],
        result=result,
        points=points,
        created_at=from_iso(row["created_at"]),
    )


def leaderboard(conn: sqlite3.Connection, content: Content, game_id: str) -> Leaderboard:
    return scoring.leaderboard(
        content,
        repo.list_teams(conn, game_id),
        repo.list_submissions(conn, game_id),
        repo.judgements_by_submission(conn, game_id),
    )


def judged_answer(
    content: Content, row: sqlite3.Row, judgement: sqlite3.Row | None
) -> JudgedAnswer | None:
    """A judging-log entry for a text answer; None for anything that isn't one."""
    challenge = content.challenge(row["challenge_id"])
    if not isinstance(challenge, QuizChallenge):
        return None
    result, decided_by = scoring.decide(challenge, row, judgement)
    return JudgedAnswer(
        submission_id=row["id"],
        challenge_id=row["challenge_id"],
        team_id=row["team_id"],
        player_name=row["player_name"],
        answer=row["answer"],
        result=result,
        verdict=judgement["verdict"] if judgement else None,
        reason=judgement["reason"] if judgement else None,
        decided_by=decided_by,
        created_at=from_iso(row["created_at"]),
    )


def judging_log(conn: sqlite3.Connection, content: Content, game_id: str) -> list[JudgedAnswer]:
    judgements = repo.judgements_by_submission(conn, game_id)
    entries = (
        judged_answer(content, row, judgements.get(row["id"]))
        for row in repo.list_submissions_newest_first(conn, game_id)
    )
    return [e for e in entries if e is not None]
