"""Map database rows to API models. Only admin views and `Me` ever include the join code."""

import sqlite3
from collections import Counter
from datetime import datetime
from typing import Literal

from skorbord import photos, repo, scoring
from skorbord.catalogue import Catalogue, item_summary
from skorbord.clock import derive_clock, from_iso
from skorbord.models import (
    Adjustment,
    AdminTeam,
    AdminView,
    CatalogueItem,
    Clock,
    Feed,
    FeedEvent,
    FeedKind,
    Gallery,
    GalleryChallenge,
    GalleryPhoto,
    GameView,
    JudgedAnswer,
    Leaderboard,
    MySubmission,
    PlayerView,
    Recap,
    RecapChallenge,
    RecapEntry,
    RecapRound,
    Result,
    TakenHint,
    TeamSummary,
    TeamView,
)
from skorbord.schema import (
    Challenge,
    Content,
    GameFact,
    GuessChallenge,
    ItemChallenge,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    Round,
    race_split,
    takes_photo,
)

Scores = dict[str, tuple[Result, int]]


def load_clock(conn: sqlite3.Connection, content: Content, game_id: str, now: datetime) -> Clock:
    return derive_clock(content, repo.get_state(conn, game_id), now)


def _players_by_team(conn: sqlite3.Connection, game_id: str) -> dict[str | None, list[PlayerView]]:
    """Players per team id; the ones in no team yet are under None."""
    grouped: dict[str | None, list[PlayerView]] = {}
    for p in repo.list_players(conn, game_id):
        grouped.setdefault(p["team_id"], []).append(PlayerView(id=p["id"], name=p["name"]))
    return grouped


def team_summary(team: sqlite3.Row) -> TeamSummary:
    return TeamSummary(id=team["id"], name=team["name"], color=team["color"])


def admin_team(conn: sqlite3.Connection, team: sqlite3.Row) -> AdminTeam:
    players = _players_by_team(conn, team["game_id"]).get(team["id"], [])
    return AdminTeam(**team_summary(team).model_dump(), players=players)


def admin_view(conn: sqlite3.Connection, game: sqlite3.Row) -> AdminView:
    players = _players_by_team(conn, game["id"])
    return AdminView(
        join_code=game["join_code"],
        teams=[
            AdminTeam(**team_summary(t).model_dump(), players=players.get(t["id"], []))
            for t in repo.list_teams(conn, game["id"])
        ],
        unassigned=players.get(None, []),
    )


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
        unassigned=players.get(None, []),
        clock=load_clock(conn, content, game["id"], now),
    )


def game_facts(conn: sqlite3.Connection, game_id: str) -> scoring.GameFacts:
    """What `GameFact` answers read, as the game stands now."""
    return {"players": len(repo.list_players(conn, game_id))}


def game_scores(conn: sqlite3.Connection, content: Content, game_id: str) -> Scores:
    """Result and points of every team's latest submission per challenge (price hunts compare
    teams, so points can need the whole game)."""
    return scoring.score_submissions(
        content,
        scoring.latest_only(repo.list_submissions(conn, game_id)),
        repo.judgements_by_submission(conn, game_id),
        game_facts(conn, game_id),
    )


def _found(judgement: sqlite3.Row | None, catalogue: Catalogue | None) -> CatalogueItem | None:
    """The catalogue item a verdict matched the answer to, if it's still in the catalogue."""
    if judgement is None or judgement["item_no"] is None or catalogue is None:
        return None
    return catalogue.item(judgement["item_no"])


def rounds_over(content: Content, clock: Clock) -> list[Round]:
    """Rounds that have ended, in game order (their answers can be revealed)."""
    ids = [r.id for r in content.rounds]
    current = ids.index(clock.round_id) if clock.round_id in ids else -1
    return [
        rnd
        for i, rnd in enumerate(content.rounds)
        if i < current or (i == current and clock.phase != "playing")
    ]


def hidden_challenges(content: Content, clock: Clock) -> set[str]:
    """Challenges whose results players can't see yet: revealed at the end of a round that
    hasn't ended (or started)."""
    over = {r.id for r in rounds_over(content, clock)}
    return {
        c.id
        for rnd in content.rounds
        if rnd.id not in over
        for c in rnd.challenges
        if c.reveal_mode == "end"
    }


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
        repo.list_adjustments(conn, game_id),
        game_facts(conn, game_id),
    )


FEED_LIMIT = 50


def _feed_kind(challenge: Challenge) -> FeedKind:
    if isinstance(challenge, PriceHuntChallenge | GuessChallenge):
        return "ranked"
    places = race_split(challenge)
    # A "race" where every place scores the same is just a challenge.
    return "race" if places is not None and min(places) != max(places) else "correct"


def feed(conn: sqlite3.Connection, content: Content, game_id: str) -> Feed:
    """What everyone may see happen, newest first: teams scoring on challenges whose results
    show at once (latest entry per team; races and ranked ones with the place it holds now)
    and host points. Results revealed at the end of a round never appear, not even once it's
    over (the results cover those). An event keeps its id while it stands, so a better price
    tag is a new event but a place changing under it isn't."""
    latest = scoring.latest_only(repo.list_submissions(conn, game_id))
    judgements = repo.judgements_by_submission(conn, game_id)
    scores = scoring.score_submissions(content, latest, judgements, game_facts(conn, game_id))
    scored: list[tuple[sqlite3.Row, Challenge, int]] = []
    for s in latest:
        challenge = content.challenge(s["challenge_id"])
        result, points = scores[s["id"]]
        shown = challenge is not None and challenge.reveal_mode == "now"
        if shown and challenge is not None and result == "correct" and points > 0:
            scored.append((s, challenge, points))
    rivals: dict[str, list[int]] = {}
    for _, challenge, points in scored:
        rivals.setdefault(challenge.id, []).append(points)
    events: list[FeedEvent] = []
    for s, challenge, points in scored:
        kind = _feed_kind(challenge)
        judgement = judgements.get(s["id"])
        at = from_iso(s["created_at"])
        if judgement is not None:
            at = max(at, from_iso(judgement["created_at"]))
        place = None if kind == "correct" else 1 + sum(p > points for p in rivals[challenge.id])
        events.append(
            FeedEvent(
                id=f"{challenge.id}.{s['team_id']}.{s['created_at']}",
                kind=kind,
                team_id=s["team_id"],
                challenge_id=challenge.id,
                points=points,
                place=place,
                at=at,
            )
        )
    events += [
        FeedEvent(
            id=f"host.{a['id']}",
            kind="host",
            team_id=a["team_id"],
            points=a["points"],
            reason=a["reason"],
            at=from_iso(a["created_at"]),
        )
        for a in repo.list_adjustments(conn, game_id)
    ]
    events.sort(key=lambda e: e.at, reverse=True)
    return Feed(events=events[:FEED_LIMIT])


def adjustment(row: sqlite3.Row) -> Adjustment:
    return Adjustment(
        id=row["id"],
        team_id=row["team_id"],
        points=row["points"],
        reason=row["reason"],
        created_at=from_iso(row["created_at"]),
    )


def adjustments(conn: sqlite3.Connection, game_id: str) -> list[Adjustment]:
    return [adjustment(a) for a in repo.list_adjustments(conn, game_id)]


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
    facts: scoring.GameFacts | None = None,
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
    value = judgement["value"] if judgement else None
    if isinstance(challenge, GuessChallenge) and isinstance(fact, GameFact):
        value = scoring.guess_target(challenge, judgement, facts or {})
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
        value=value,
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
    facts = game_facts(conn, game_id)
    entries = (
        judged_answer(
            content, row, judgements.get(row["id"]), catalogue, extras.get(row["id"]), facts
        )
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


def revealed_answer(
    challenge: Challenge,
    judgements: list[sqlite3.Row | None],
    catalogue: Catalogue | None,
    facts: scoring.GameFacts | None = None,
) -> tuple[str | None, str | None]:
    """The right answer as text, and the catalogue item behind it. The content's `solution`
    wins; catalogue facts are looked up (a guess uses the target it was scored with), game
    facts read from `facts`."""
    text = challenge.solution
    if not isinstance(challenge, QuizChallenge | GuessChallenge):
        return text, None
    answer = challenge.answer
    if isinstance(answer, GameFact):
        target = (facts or {}).get(answer.game)
        if text is None and target is not None:
            text = scoring.format_number(None, target)
        return text, None
    if not isinstance(answer, ItemFact):
        if text is None:
            text = answer if isinstance(answer, str) else scoring.format_number(None, answer)
        return text, None
    item = catalogue.item(answer.item_no) if catalogue is not None else None
    if text is None and isinstance(challenge, GuessChallenge):
        target = next((j["value"] for j in judgements if j and j["value"] is not None), None)
        if target is None and item is not None:
            target = scoring.fact_number(answer, item)
        text = None if target is None else scoring.format_number(answer.field, target)
    elif text is None and item is not None:
        text = scoring.fact_text(answer, item)
    return text, item_summary(item) if item is not None else None


def recap(
    conn: sqlite3.Connection,
    content: Content,
    game_id: str,
    clock: Clock,
    catalogue: Catalogue | None,
) -> Recap:
    """Answers and every team's (latest) entry for the rounds that are over. Photos only once
    the game is over: until then they'd show other teams' finds (the gallery rule)."""
    with_photos = clock.phase == "finished"
    rows = repo.list_submissions_with_names(conn, game_id)
    latest = scoring.latest_only(rows)
    judgements = repo.judgements_by_submission(conn, game_id)
    facts = game_facts(conn, game_id)
    scores = scoring.score_submissions(content, latest, judgements, facts)
    extras = repo.extra_photos_by_submission(conn, game_id) if with_photos else {}
    attempts = Counter((r["team_id"], r["challenge_id"]) for r in rows)
    hints = {(h["team_id"], h["challenge_id"]) for h in repo.list_hints(conn, game_id)}
    by_challenge: dict[str, list[sqlite3.Row]] = {}
    for row in latest:
        by_challenge.setdefault(row["challenge_id"], []).append(row)

    def entry(challenge: Challenge, row: sqlite3.Row) -> RecapEntry:
        judgement = judgements.get(row["id"])
        result, points = scores[row["id"]]
        found = _found(judgement, catalogue)
        value: float | None = None
        off_by: float | None = None
        if isinstance(challenge, GuessChallenge):
            value = scoring.first_number(row["answer"])
            off_by = scoring.guess_distance(challenge, row, judgement, facts)
        elif isinstance(challenge, PriceHuntChallenge):
            value = scoring.hunt_value(challenge, judgement)
        paths = [row["photo_path"], *extras.get(row["id"], [])] if row["photo_path"] else []
        return RecapEntry(
            team_id=row["team_id"],
            player_name=row["player_name"],
            answer=row["answer"],
            photo_urls=[f"{photos.URL_PREFIX}{p}" for p in paths] if with_photos else [],
            found=item_summary(found)
            if found is not None and isinstance(challenge, ItemChallenge | PriceHuntChallenge)
            else None,
            value=value,
            off_by=off_by,
            result=result,
            points=points,
            attempts=attempts[(row["team_id"], row["challenge_id"])],
            hint=(row["team_id"], row["challenge_id"]) in hints,
            created_at=from_iso(row["created_at"]),
        )

    def challenge_recap(challenge: Challenge) -> RecapChallenge:
        submitted = by_challenge.get(challenge.id, [])
        answer, item = revealed_answer(
            challenge, [judgements.get(r["id"]) for r in submitted], catalogue, facts
        )
        entries = [entry(challenge, r) for r in submitted]
        return RecapChallenge(
            challenge_id=challenge.id,
            answer=answer,
            answer_item=item,
            hint=challenge.hint,
            # Most points first; ties keep submission order (the earliest first).
            entries=sorted(entries, key=lambda e: -e.points),
        )

    return Recap(
        rounds=[
            RecapRound(round_id=rnd.id, challenges=[challenge_recap(c) for c in rnd.challenges])
            for rnd in rounds_over(content, clock)
        ],
        adjustments=adjustments(conn, game_id),
        photos=with_photos,
    )
