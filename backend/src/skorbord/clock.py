"""The round clock: derived from content + stored round facts, never stored as a "phase"."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from skorbord.models import Clock, Phase
from skorbord.schema import Content, Round

ClockFn = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(UTC)


def to_iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def from_iso(text: str) -> datetime:
    return datetime.fromisoformat(text)


def started_key(round_id: str) -> str:
    return f"round.{round_id}.started_at"


def ended_key(round_id: str) -> str:
    return f"round.{round_id}.ended_at"


def extra_key(round_id: str) -> str:
    return f"round.{round_id}.extra_minutes"


def _deadline(rnd: Round, state: dict[str, str], started: datetime) -> datetime:
    extra = int(state.get(extra_key(rnd.id), "0"))
    deadline = started + timedelta(minutes=rnd.minutes + extra)
    ended = state.get(ended_key(rnd.id))
    return min(deadline, from_iso(ended)) if ended else deadline


def _phase(running: bool, *, has_next: bool) -> Phase:
    if running:
        return "playing"
    return "break" if has_next else "finished"


def derive_clock(content: Content, state: dict[str, str], now: datetime) -> Clock:
    """Compute the clock from `state` (key -> raw string value) at time `now`."""
    rounds = content.rounds
    started = [i for i, r in enumerate(rounds) if started_key(r.id) in state]
    if not started:
        first = rounds[0].id if rounds else None
        return Clock(
            phase="lobby",
            round_id=None,
            round_started_at=None,
            deadline=None,
            next_round_id=first,
            server_now=now,
        )
    index = started[-1]
    current = rounds[index]
    started_at = from_iso(state[started_key(current.id)])
    deadline = _deadline(current, state, started_at)
    next_round = rounds[index + 1] if index + 1 < len(rounds) else None
    phase = _phase(now < deadline, has_next=next_round is not None)
    return Clock(
        phase=phase,
        round_id=current.id,
        round_started_at=started_at,
        deadline=deadline,
        next_round_id=next_round.id if next_round else None,
        server_now=now,
    )
