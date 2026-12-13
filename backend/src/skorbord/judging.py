"""Judging answers and photos, and recovering judgements lost to a restart.

Some verdicts need no model: answers checked against the IKEA catalogue are recorded at once
(`judge_now`). The rest go to the model in the background (`judge_submission`), with catalogue
facts as context where the challenge points at items, unless a guard (guard.py) stops them: the
budget is used up, the answer looks like instructions to the model, or the team already had the
same answer judged. Either way a verdict is stored once, with how many model calls it took.
"""

import logging
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from skorbord import photos, repo, scoring
from skorbord.catalogue import Catalogue, CatalogueStore, format_item_no, item_summary
from skorbord.events import Broker
from skorbord.guard import GUARD_MODEL, MODEL_MAX_PHOTO_BYTES, Budget, screen
from skorbord.judge import Judge, Photo, TagCandidate, TagReading, Verdict, VerdictName
from skorbord.models import CatalogueItem
from skorbord.schema import (
    Challenge,
    Content,
    GuessChallenge,
    ItemChallenge,
    ItemCheck,
    ItemFact,
    PriceHuntChallenge,
    QuizChallenge,
    TagChallenge,
    takes_photo,
)

logger = logging.getLogger(__name__)

# How many catalogue items to show the model when a tag's article number isn't found.
TAG_CANDIDATES = 8


@dataclass(frozen=True)
class Judged:
    verdict: VerdictName
    reason: str
    model: str
    item_no: str | None = None
    price_gbp: float | None = None
    retake: bool = False  # couldn't read the photo: ask the team to take it again
    value: float | None = None  # a guess's target, a price hunt's saving
    calls: int = 0  # model calls it took


class Metered:
    """The judge for one submission: every call is checked against the budget and counted.
    A call the budget refuses isn't made; the verdict goes to the host."""

    def __init__(
        self, judge: Judge, budget: Budget, conn: sqlite3.Connection, game_id: str
    ) -> None:
        self.model = judge.model
        self.calls = 0
        self._judge, self._budget, self._conn, self._game_id = judge, budget, conn, game_id

    def _refusal(self) -> str | None:
        refusal = self._budget.refusal(self._conn, self._game_id)
        if refusal is None:
            self._budget.spend(self._game_id)
            self.calls += 1
        return refusal

    async def judge_text(
        self,
        *,
        question: str,
        expected: str,
        accepted: tuple[str, ...],
        criteria: str | None,
        answer: str,
    ) -> Verdict:
        if refusal := self._refusal():
            return Verdict(verdict="unsure", reason=refusal)
        return await self._judge.judge_text(
            question=question,
            expected=expected,
            accepted=accepted,
            criteria=criteria,
            answer=answer,
        )

    async def judge_photo(
        self, *, challenge: str, criteria: str | None, photos: Sequence[Photo]
    ) -> Verdict:
        if refusal := self._refusal():
            return Verdict(verdict="unsure", reason=refusal)
        return await self._judge.judge_photo(challenge=challenge, criteria=criteria, photos=photos)

    async def read_tag(
        self,
        *,
        challenge: str,
        criteria: str | None,
        photo: bytes,
        mime: str,
        candidates: list[TagCandidate] | None = None,
    ) -> TagReading:
        if refusal := self._refusal():
            return TagReading(status="error", reason=refusal)
        return await self._judge.read_tag(
            challenge=challenge, criteria=criteria, photo=photo, mime=mime, candidates=candidates
        )


def catalogue_model(catalogue: Catalogue | None) -> str:
    """Model name for catalogue verdicts, e.g. "catalogue:2026-11-28" (the snapshot used)."""
    if catalogue is None:
        return scoring.CATALOGUE_MODEL
    return f"{scoring.CATALOGUE_MODEL}:{catalogue.meta.get('date', '?')}"


def fact_texts(fact: ItemFact, item: CatalogueItem) -> list[str]:
    """The fact as answer text(s) for the model, e.g. ["£55.00"] or ["aisle 07", "aisle 09"]."""
    match fact.field:
        case "price":
            return [f"£{item.price_gbp:.2f}"] if item.price_gbp is not None else []
        case "quantity" | "packages":
            number = scoring.fact_number(fact, item)
            return [] if number is None else [f"{number:g}"]
        case "aisle" | "aisle_bin":
            pairs = dict.fromkeys(scoring.aisle_bins(item))
            if fact.field == "aisle":
                return list(dict.fromkeys(f"aisle {a:02d}" for a, _ in pairs))
            return [f"aisle {a:02d}, bin {b:02d}" for a, b in pairs if b is not None]
        case _:
            text: str | None = getattr(item, fact.field)
            return [text] if text else []


def _no_catalogue(model: str) -> Judged:
    return Judged("unsure", "No IKEA catalogue is loaded", model)


def catalogue_verdict(
    challenge: Challenge, row: scoring.Row, catalogue: Catalogue | None
) -> Judged | None:
    """A verdict from the catalogue alone, or None when the model has to judge."""
    model = catalogue_model(catalogue)
    answer = row["answer"] or ""
    if isinstance(challenge, ItemChallenge):
        if catalogue is None:
            return _no_catalogue(model)
        item = catalogue.item(answer)
        if item is None:
            return Judged("unsure", f"{answer[:20]!r} isn't an item in the catalogue", model)
        ok = scoring.check_item(challenge.check, item)
        reason = f"{item_summary(item)}: {'meets' if ok else 'does not meet'} the challenge"
        verdict: VerdictName = "correct" if ok else "incorrect"
        return Judged(verdict, reason, model, item.item_no, item.price_gbp)
    if isinstance(challenge, GuessChallenge):
        return _guess_verdict(challenge, catalogue, model)
    if not (isinstance(challenge, QuizChallenge) and isinstance(challenge.answer, ItemFact)):
        return None
    fact = challenge.answer
    if catalogue is None:
        return _no_catalogue(model)
    item = catalogue.item(fact.item_no)
    if item is None:
        return Judged("unsure", f"Item {fact.item_no} isn't in the catalogue", model)
    matches = scoring.fact_matches(fact, item, answer)
    if matches is None:
        return Judged("unsure", f"The catalogue has no {fact.field} for {item.name}", model)
    if matches:
        return Judged("correct", f"Matches the catalogue ({fact.field})", model, item.item_no)
    if challenge.judge == "exact":
        expected = ", ".join(fact_texts(fact, item))
        return Judged("incorrect", f"Catalogue says {expected}", model, item.item_no)
    return None  # e.g. "aisle seven": let the model judge, with the catalogue's answer


def _guess_verdict(
    challenge: GuessChallenge, catalogue: Catalogue | None, model: str
) -> Judged | None:
    """A guess at a catalogue number: record the number it's measured against."""
    fact = challenge.answer
    if not isinstance(fact, ItemFact):
        return None
    if catalogue is None:
        return _no_catalogue(model)
    item = catalogue.item(fact.item_no)
    if item is None:
        return Judged("unsure", f"Item {fact.item_no} isn't in the catalogue", model)
    target = scoring.fact_number(fact, item)
    if target is None:
        return Judged("unsure", f"The catalogue has no {fact.field} for {item.name}", model)
    reason = f"Catalogue: {item.name} {fact.field} {target:g}"
    return Judged("correct", reason, model, item.item_no, value=target)


def price_verdict(
    check: ItemCheck, item: CatalogueItem, tag_price: float | None, model: str
) -> Judged:
    """Judge a price-hunt item. The catalogue price counts; a tag that disagrees goes to the
    host."""
    summary = item_summary(item)
    price = item.price_gbp
    if not scoring.check_item(check, item):
        return Judged("incorrect", f"{summary}: doesn't meet the challenge", model, item.item_no)
    if price is None:
        return Judged("unsure", f"{item.name}: no price in the catalogue", model, item.item_no)
    if tag_price is not None and abs(tag_price - price) >= 0.005:
        reason = f"Tag says £{tag_price:.2f}, catalogue £{price:.2f} ({item.name})"
        return Judged("unsure", reason, model, item.item_no, price)
    return Judged("correct", summary, model, item.item_no, price)


def _candidate(item: CatalogueItem) -> TagCandidate:
    words = [w for w in (item.type, item.design, item.measure) if w]
    return TagCandidate(
        article_number=format_item_no(item.item_no),
        name=item.name,
        description=", ".join(words),
        price_gbp=item.price_gbp,
    )


def saving_verdict(judged: Judged, item: CatalogueItem) -> Judged:
    """For a hunt for the biggest saving: the saving that counts, from the catalogue."""
    if judged.verdict != "correct":
        return judged
    saved = scoring.saving(item)
    if saved is None:
        reason = f"{item.name}: no lower price in the catalogue; check the tag"
        return replace(judged, verdict="unsure", reason=reason)
    return replace(judged, reason=f"{judged.reason}, saves £{saved:.2f}", value=saved)


async def _read_price_tag(
    judge: Judge,
    challenge: TagChallenge,
    photo: bytes,
    mime: str,
    catalogue: Catalogue | None,
) -> Judged:
    model = judge.model
    if catalogue is None:
        return _no_catalogue(model)

    async def read(candidates: list[TagCandidate] | None = None) -> TagReading:
        return await judge.read_tag(
            challenge=challenge.prompt,
            criteria=challenge.criteria,
            photo=photo,
            mime=mime,
            candidates=candidates,
        )

    reading = await read()
    if reading.status == "error":
        return Judged("error", reading.reason, model)
    if reading.status == "not_a_tag":
        return Judged("incorrect", reading.reason, model)
    if reading.status == "unreadable":
        # Blurry or cut off: the team can fix that faster than the host can.
        return Judged("incorrect", reading.reason, model, retake=True)
    item = catalogue.item(reading.item_no) if reading.item_no else None
    if item is None and reading.name:
        # Misread digits? Show the model the catalogue items with that name and let it pick.
        candidates = catalogue.search(reading.name, limit=TAG_CANDIDATES)
        if candidates:
            second = await read([_candidate(c) for c in candidates])
            picked = {c.item_no: c for c in candidates}.get(second.item_no or "")
            if second.status == "read" and picked is not None:
                item, reading = picked, second
    if item is None:
        seen = " ".join(x for x in (reading.item_no, reading.name) if x) or "nothing legible"
        return Judged("unsure", f"Tag reads {seen}; not in the catalogue", model)
    judged = price_verdict(challenge.check, item, reading.price_gbp, model)
    if isinstance(challenge, PriceHuntChallenge) and challenge.measure == "saving":
        return saving_verdict(judged, item)
    return judged


def _load_photos(
    challenge: Challenge, names: Sequence[str], photos_dir: Path
) -> list[Photo] | None:
    """The submission's photos with their labels, or None if a file is missing."""
    labels: Sequence[str | None] = challenge.photos or (None,)
    loaded = []
    for name, label in zip(names, labels, strict=False):
        path = photos.path_for(photos_dir, name)
        if path is None:
            return None
        loaded.append(Photo(label=label, data=path.read_bytes(), mime=photos.mime_type(name)))
    return loaded or None


async def _judge_photos(judge: Judge, challenge: Challenge, shots: list[Photo]) -> Judged:
    assert takes_photo(challenge)
    v = await judge.judge_photo(
        challenge=challenge.prompt, criteria=challenge.criteria, photos=shots
    )
    return Judged(v.verdict, v.reason, judge.model)


async def _judge_tag(
    judge: Judge, challenge: TagChallenge, shots: list[Photo], catalogue: Catalogue | None
) -> Judged:
    """Read the tag (the first photo); with more photos, the model checks them all too."""
    tag = shots[0]
    judged = await _read_price_tag(judge, challenge, tag.data, tag.mime, catalogue)
    if judged.verdict != "correct" or len(shots) == 1:
        return judged
    seen = await _judge_photos(judge, challenge, shots)
    if seen.verdict == "correct":
        return judged
    verdict: VerdictName = "incorrect" if seen.verdict == "incorrect" else "unsure"
    return replace(judged, verdict=verdict, reason=f"{judged.reason}. Photos: {seen.reason}")


async def _ask(
    judge: Judge,
    challenge: Challenge,
    row: sqlite3.Row,
    photo_names: Sequence[str],
    photos_dir: Path,
    catalogue: Catalogue | None,
) -> Judged:
    if takes_photo(challenge):
        shots = _load_photos(challenge, photo_names, photos_dir)
        if shots is None:
            return Judged("error", "Photo file is missing", judge.model)
        if any(len(shot.data) > MODEL_MAX_PHOTO_BYTES for shot in shots):
            return Judged("unsure", "Photo too large for the judge", GUARD_MODEL)
        if isinstance(challenge, PriceHuntChallenge | ItemChallenge):
            return await _judge_tag(judge, challenge, shots, catalogue)
        return await _judge_photos(judge, challenge, shots)
    assert isinstance(challenge, QuizChallenge)
    expected, accepted, criteria, item_no = challenge.answer, challenge.accepted, None, None
    if isinstance(expected, ItemFact):
        # catalogue_verdict ran first, so the catalogue and the item are there.
        assert catalogue is not None
        item = catalogue.item(expected.item_no)
        assert item is not None
        texts = fact_texts(expected, item)
        expected, accepted, item_no = texts[0], (*accepted, *texts[1:]), item.item_no
        criteria = f"From the store's catalogue: {item_summary(item, full=True)}."
    criteria = "\n".join(c for c in (challenge.criteria, criteria) if c) or None
    v = await judge.judge_text(
        question=challenge.prompt,
        expected=expected,
        accepted=accepted,
        criteria=criteria,
        answer=scoring.clean(row["answer"]),
    )
    return Judged(v.verdict, v.reason, judge.model, item_no)


def _without_model(conn: sqlite3.Connection, row: sqlite3.Row) -> Judged | None:
    """A verdict for a typed answer that mustn't (or needn't) go to the model, else None:
    it looks like instructions to the model, or the team had the same answer judged before
    (the earlier verdict counts again; one the host overrode doesn't)."""
    if row["answer"] is None:
        return None  # a photo
    refusal = screen(scoring.clean(row["answer"]))
    if refusal is not None:
        return Judged("unsure", refusal, GUARD_MODEL)
    same = scoring.normalize(row["answer"])
    for earlier in repo.earlier_verdicts(conn, row):
        if (
            earlier["status"] == "pending"
            and earlier["verdict"] in ("correct", "incorrect")
            and earlier["model"] != GUARD_MODEL
            and scoring.normalize(earlier["answer"] or "") == same
        ):
            reason = f"Same as an earlier answer: {earlier['reason']}"
            return Judged(earlier["verdict"], reason, earlier["model"], earlier["item_no"])
    return None


def _record(conn: sqlite3.Connection, submission_id: str, judged: Judged, now: datetime) -> None:
    repo.insert_judgement(
        conn,
        submission_id,
        judged.verdict,
        judged.reason,
        judged.model,
        now,
        judged.item_no,
        judged.price_gbp,
        judged.retake,
        judged.value,
        judged.calls,
    )


def _pending(
    conn: sqlite3.Connection, content: Content, submission_id: str
) -> tuple[sqlite3.Row, Challenge] | None:
    """The submission and its challenge, if it still needs a verdict."""
    row = conn.execute("SELECT * FROM submissions WHERE id = ?", (submission_id,)).fetchone()
    if row is None or row["status"] != "pending" or repo.get_judgement(conn, submission_id):
        return None
    challenge = content.challenge(row["challenge_id"])
    if challenge is None or not scoring.needs_judgement(challenge, row):
        return None
    return row, challenge


def judge_now(
    conn: sqlite3.Connection,
    content: Content,
    catalogue: Catalogue | None,
    submission_id: str,
    now: datetime,
) -> bool:
    """Record a verdict that needs no model (a catalogue check). True once it has a verdict
    or needs none; False when the model still has to judge it."""
    pending = _pending(conn, content, submission_id)
    if pending is None:
        return True
    row, challenge = pending
    if takes_photo(challenge):
        return False  # catalogue_verdict reads typed answers; a tag photo needs the model
    judged = catalogue_verdict(challenge, row, catalogue)
    if judged is None:
        return False
    _record(conn, submission_id, judged, now)
    return True


async def judge_submission(
    conn: sqlite3.Connection,
    judge: Judge,
    broker: Broker,
    content: Content,
    photos_dir: Path,
    catalogues: CatalogueStore,
    budget: Budget,
    submission_id: str,
    now: datetime,
) -> None:
    """Judge one stored submission (catalogue first, then the guards, else the model) and
    record it once."""
    if judge_now(conn, content, catalogues.current, submission_id, now):
        broker.publish()
        return
    pending = _pending(conn, content, submission_id)
    assert pending is not None
    row, challenge = pending
    judged = _without_model(conn, row)
    if judged is None and (refusal := budget.refusal(conn, row["game_id"])):
        judged = Judged("unsure", refusal, GUARD_MODEL)
    if judged is None:
        metered = Metered(judge, budget, conn, row["game_id"])
        try:
            names = repo.photo_paths(conn, row)
            judged = await _ask(metered, challenge, row, names, photos_dir, catalogues.current)
        except Exception:  # never leave an answer stuck on "checking": send it to the host
            logger.exception("judging submission %s failed", submission_id)
            judged = Judged("error", "Judge crashed", judge.model)
        judged = replace(judged, calls=metered.calls)
    if repo.get_submission(conn, row["game_id"], submission_id) is None:
        return  # deleted (with its game) while the model was judging it
    _record(conn, submission_id, judged, now)
    broker.publish()


async def recover_unjudged(
    conn: sqlite3.Connection,
    judge: Judge,
    broker: Broker,
    content: Content,
    photos_dir: Path,
    catalogues: CatalogueStore,
    budget: Budget,
    now: datetime,
) -> None:
    """Judge answers left without a verdict (e.g. the process restarted mid-judging)."""
    for row in repo.list_unjudged_submissions(conn):
        await judge_submission(
            conn, judge, broker, content, photos_dir, catalogues, budget, row["id"], now
        )
