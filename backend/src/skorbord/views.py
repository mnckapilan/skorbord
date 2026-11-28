"""Map database rows to API models. Only admin views ever include invite codes."""

import sqlite3
from datetime import datetime
from typing import Literal

from skorbord import photos, repo, scoring
from skorbord.catalogue import Catalogue, item_summary
from skorbord.clock import derive_clock, from_iso
from skorbord.models import (
    AdminTeam,
    CatalogueItem,
    Clock,
    Gallery,
    GalleryChallenge,
    GalleryPhoto,
    GameView,
    JudgedAnswer,
    Leaderboard,
    MySubmission,
    PlayerView,
    Result,
    TakenHint,
    TeamSummary,
    TeamView,
)
from skorbord.schema import (
    Content,
    GuessChallenge,
    ItemChallenge,
    ItemFact,
    QuizChallenge,
    takes_photo,
)

Scores = dict[str, tuple[Result, int]]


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


def game_scores(conn: sqlite3.Connection, content: Content, game_id: str) -> Scores:
    """Result and points of every team's latest submission per challenge (price hunts compare
    teams, so points can need the whole game)."""
    return scoring.score_submissions(
        content,
        scoring.latest_only(repo.list_submissions(conn, game_id)),
        repo.judgements_by_submission(conn, game_id),
    )


def _found(judgement: sqlite3.Row | None, catalogue: Catalogue | None) -> CatalogueItem | None:
    """The catalogue item a verdict matched the answer to, if it's still in the catalogue."""
    if judgement is None or judgement["item_no"] is None or catalogue is None:
        return None
    return catalogue.item(judgement["item_no"])


def hidden_challenges(content: Content, clock: Clock) -> set[str]:
    """Challenges whose results players can't see yet: revealed at the end of a round that
    hasn't ended (or started)."""
    ids = [r.id for r in content.rounds]
    current = ids.index(clock.round_id) if clock.round_id in ids else -1
    hidden: set[str] = set()
    for i, rnd in enumerate(content.rounds):
        over = i < current or (i == current and clock.phase != "playing")
        if not over:
            hidden |= {c.id for c in rnd.challenges if c.reveal_mode == "end"}
    return hidden


def can_change(
    content: Content, clock: Clock, row: sqlite3.Row, judgement: sqlite3.Row | None
) -> bool:
    """Whether the team may replace this (latest) answer right now."""
    challenge = content.challenge(row["challenge_id"])
    rnd = scoring.round_of(content, row["challenge_id"])
    if challenge is None or rnd is None:
        return False
    if clock.phase != "playing" or clock.round_id != rnd.id:
        return False
    return scoring.can_change(challenge, row, judgement)


def my_submission(
    conn: sqlite3.Connection,
    content: Content,
    row: sqlite3.Row,
    catalogue: Catalogue | None,
    clock: Clock,
    scores: Scores | None = None,
    attempts: int | None = None,
) -> MySubmission:
    """One of your own team's (latest) submissions. Pass `scores` (game_scores) and `attempts`
    when listing many. A result revealed at the end stays "hidden" until then."""
    judgement = repo.get_judgement(conn, row["id"])
    scores = scores if scores is not None else game_scores(conn, content, row["game_id"])
    result, points = scores.get(row["id"]) or scoring.submission_points(content, row, judgement)
    challenge = content.challenge(row["challenge_id"])
    found = _found(judgement, catalogue)
    # What you found, for answers that name an item: not for quiz facts or guesses (that would
    # give the answer away).
    show = found is not None and not isinstance(challenge, QuizChallenge | GuessChallenge)
    if row["challenge_id"] in hidden_challenges(content, clock):
        result, points = "hidden", 0
    urls = [u for u in map(photos.url, repo.photo_paths(conn, row)) if u]
    if attempts is None:
        attempts = repo.count_attempts(conn, row["game_id"], row["team_id"], row["challenge_id"])
    return MySubmission(
        id=row["id"],
        challenge_id=row["challenge_id"],
        answer=row["answer"],
        photo_url=photos.url(row["photo_path"]),
        photo_urls=urls,
        player_id=row["player_id"],
        player_name=row["player_name"],
        result=result,
        points=points,
        found=item_summary(found) if show and found is not None else None,
        can_change=can_change(content, clock, row, judgement),
        attempts=attempts,
        created_at=from_iso(row["created_at"]),
    )


def leaderboard(
    conn: sqlite3.Connection, content: Content, game_id: str, now: datetime
) -> Leaderboard:
    return scoring.leaderboard(
        content,
        repo.list_teams(conn, game_id),
        repo.list_submissions(conn, game_id),
        repo.judgements_by_submission(conn, game_id),
        repo.list_hints(conn, game_id),
        hidden_challenges(content, load_clock(conn, content, game_id, now)),
    )


def taken_hints(
    conn: sqlite3.Connection, content: Content, game_id: str, team_id: str
) -> list[TakenHint]:
    """The hints a team asked for (those still in the content)."""
    out = []
    for h in repo.list_hints(conn, game_id):
        challenge = content.challenge(h["challenge_id"])
        if h["team_id"] != team_id or challenge is None or challenge.hint is None:
            continue
        out.append(
            TakenHint(
                challenge_id=challenge.id,
                hint=challenge.hint,
                cost=challenge.hint_cost,
                player_name=h["player_name"],
                created_at=from_iso(h["created_at"]),
            )
        )
    return out


def judged_answer(
    content: Content,
    row: sqlite3.Row,
    judgement: sqlite3.Row | None,
    catalogue: Catalogue | None,
    extra_photos: list[str] | None = None,
) -> JudgedAnswer | None:
    """A judging-log entry for a typed answer, guess or photo; None for anything else."""
    challenge = content.challenge(row["challenge_id"])
    judged = isinstance(challenge, QuizChallenge | ItemChallenge | GuessChallenge) or (
        challenge is not None and takes_photo(challenge)
    )
    if challenge is None or not judged:
        return None
    result, decided_by = scoring.decide(challenge, row, judgement)
    item = _found(judgement, catalogue)
    fact = challenge.answer if isinstance(challenge, QuizChallenge | GuessChallenge) else None
    paths = [row["photo_path"], *(extra_photos or [])] if row["photo_path"] else []
    if item is None and isinstance(fact, ItemFact) and catalogue is not None:
        item = catalogue.item(fact.item_no)
    return JudgedAnswer(
        submission_id=row["id"],
        challenge_id=row["challenge_id"],
        team_id=row["team_id"],
        player_name=row["player_name"],
        answer=row["answer"],
        photo_url=photos.url(row["photo_path"]),
        photo_urls=[f"{photos.URL_PREFIX}{p}" for p in paths],
        result=result,
        verdict=judgement["verdict"] if judgement else None,
        reason=judgement["reason"] if judgement else None,
        source=_source(judgement),
        decided_by=decided_by,
        item=item,
        price_gbp=judgement["price_gbp"] if judgement else None,
        value=judgement["value"] if judgement else None,
        created_at=from_iso(row["created_at"]),
    )


def _source(judgement: sqlite3.Row | None) -> Literal["model", "catalogue"] | None:
    if judgement is None:
        return None
    return "catalogue" if judgement["model"].startswith(scoring.CATALOGUE_MODEL) else "model"


def judging_log(
    conn: sqlite3.Connection, content: Content, game_id: str, catalogue: Catalogue | None
) -> list[JudgedAnswer]:
    judgements = repo.judgements_by_submission(conn, game_id)
    extras = repo.extra_photos_by_submission(conn, game_id)
    entries = (
        judged_answer(content, row, judgements.get(row["id"]), catalogue, extras.get(row["id"]))
        for row in repo.list_submissions_newest_first(conn, game_id)
    )
    return [e for e in entries if e is not None]


def gallery(conn: sqlite3.Connection, content: Content, game_id: str) -> Gallery:
    """Every photo taken, rejected ones too, grouped by challenge in game order."""
    by_challenge: dict[str, list[GalleryPhoto]] = {}
    judgements = repo.judgements_by_submission(conn, game_id)
    extras = repo.extra_photos_by_submission(conn, game_id)
    for row in repo.list_submissions(conn, game_id):
        if row["photo_path"] is None:
            continue
        paths = [row["photo_path"], *extras.get(row["id"], [])]
        # With its verdict: a photo the model accepted counts (without it, it'd be "checking").
        result, _ = scoring.submission_points(content, row, judgements.get(row["id"]))
        by_challenge.setdefault(row["challenge_id"], []).append(
            GalleryPhoto(
                submission_id=row["id"],
                team_id=row["team_id"],
                photo_url=f"{photos.URL_PREFIX}{row['photo_path']}",
                photo_urls=[f"{photos.URL_PREFIX}{p}" for p in paths],
                counted=result == "correct",
            )
        )
    return Gallery(
        challenges=[
            GalleryChallenge(challenge_id=c.id, photos=by_challenge[c.id])
            for c in content.challenges()
            if c.id in by_challenge
        ]
    )
