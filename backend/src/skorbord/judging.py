"""Judging text answers in the background, and recovering judgements lost to a restart."""

import logging
import sqlite3
from datetime import datetime

from skorbord import repo, scoring
from skorbord.events import Broker
from skorbord.judge import Judge, Verdict
from skorbord.schema import Content, QuizChallenge

logger = logging.getLogger(__name__)


async def judge_submission(
    conn: sqlite3.Connection,
    judge: Judge,
    broker: Broker,
    content: Content,
    submission_id: str,
    now: datetime,
) -> None:
    """Ask the judge about one stored submission and record the verdict (once)."""
    row = conn.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
    if row is None or row["status"] != "pending" or repo.get_judgement(conn, submission_id):
        return
    challenge = content.challenge(row["challenge_id"])
    if not isinstance(challenge, QuizChallenge) or not scoring.needs_model(
        challenge, row["answer"]
    ):
        return
    try:
        verdict = await judge.judge_text(
            question=challenge.prompt,
            expected=challenge.answer,
            accepted=challenge.accepted,
            criteria=challenge.criteria,
            answer=row["answer"],
        )
    except Exception:  # never leave an answer stuck on "checking": send it to the host
        logger.exception("judging submission %s failed", submission_id)
        verdict = Verdict(verdict="error", reason="Judge crashed")
    repo.insert_judgement(conn, submission_id, verdict.verdict, verdict.reason, judge.model, now)
    broker.publish()


async def recover_unjudged(
    conn: sqlite3.Connection, judge: Judge, broker: Broker, content: Content, now: datetime
) -> None:
    """Judge answers left without a verdict (e.g. the process restarted mid-judging)."""
    for row in repo.list_unjudged_submissions(conn):
        await judge_submission(conn, judge, broker, content, row["id"], now)
