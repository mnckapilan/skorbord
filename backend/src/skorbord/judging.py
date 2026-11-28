"""Judging text answers and photos in the background, and recovering judgements lost to a
restart."""

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from skorbord import photos, repo, scoring
from skorbord.events import Broker
from skorbord.judge import Judge, Verdict
from skorbord.schema import Challenge, Content, QuizChallenge, takes_photo

logger = logging.getLogger(__name__)


async def _ask(judge: Judge, challenge: Challenge, row: sqlite3.Row, photos_dir: Path) -> Verdict:
    if takes_photo(challenge):
        path = photos.path_for(photos_dir, row["photo_path"])
        if path is None:
            return Verdict(verdict="error", reason="Photo file is missing")
        return await judge.judge_photo(
            challenge=challenge.prompt,
            criteria=challenge.criteria,
            photo=path.read_bytes(),
            mime=photos.mime_type(row["photo_path"]),
        )
    assert isinstance(challenge, QuizChallenge)
    return await judge.judge_text(
        question=challenge.prompt,
        expected=challenge.answer,
        accepted=challenge.accepted,
        criteria=challenge.criteria,
        answer=row["answer"],
    )


async def judge_submission(
    conn: sqlite3.Connection,
    judge: Judge,
    broker: Broker,
    content: Content,
    photos_dir: Path,
    submission_id: str,
    now: datetime,
) -> None:
    """Ask the judge about one stored submission and record the verdict (once)."""
    row = conn.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
    if row is None or row["status"] != "pending" or repo.get_judgement(conn, submission_id):
        return
    challenge = content.challenge(row["challenge_id"])
    if challenge is None or not scoring.needs_model(challenge, row):
        return
    try:
        verdict = await _ask(judge, challenge, row, photos_dir)
    except Exception:  # never leave an answer stuck on "checking": send it to the host
        logger.exception("judging submission %s failed", submission_id)
        verdict = Verdict(verdict="error", reason="Judge crashed")
    repo.insert_judgement(conn, submission_id, verdict.verdict, verdict.reason, judge.model, now)
    broker.publish()


async def recover_unjudged(
    conn: sqlite3.Connection,
    judge: Judge,
    broker: Broker,
    content: Content,
    photos_dir: Path,
    now: datetime,
) -> None:
    """Judge answers left without a verdict (e.g. the process restarted mid-judging)."""
    for row in repo.list_unjudged_submissions(conn):
        await judge_submission(conn, judge, broker, content, photos_dir, row["id"], now)
