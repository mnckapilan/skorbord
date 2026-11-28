"""Everything a run observes: every request, live update, submission and finding, written as
JSONL as it happens (so a crashed run still leaves a log) and summarised in the report."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

Severity = Literal["fail", "warn", "info"]


@dataclass
class Finding:
    scenario: str
    check: str
    severity: Severity
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class Request:
    scenario: str
    actor: str
    method: str
    route: str  # path with ids replaced, e.g. /api/games/{id}/leaderboard
    status: int | None  # None: the request failed (network)
    error: str | None
    sent: float  # monotonic seconds
    ms: float
    mutation: bool


@dataclass
class Verdict:
    """What the sim meant an answer to be, against what the server decided."""

    scenario: str
    challenge_id: str
    answer: str
    intended: str  # correct / incorrect / retake / review / unknown
    result: str | None  # the server's final result
    verdict: str | None  # the judge's verdict (None: no model or catalogue verdict)
    decided_by: str | None
    reason: str | None


class Recorder:
    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        self._log = (out_dir / "events.jsonl").open("a", encoding="utf-8")
        self.scenario = "-"
        self.requests: list[Request] = []
        self.findings: list[Finding] = []
        self.verdicts: list[Verdict] = []
        # (scenario, phone, monotonic time) of every `changed` a phone received
        self.live: list[tuple[str, str, float]] = []
        self.live_connects: dict[str, int] = {}
        self.scenario_times: dict[str, tuple[float, float]] = {}
        self.notes: dict[str, list[str]] = {}
        self.started = time.time()

    def event(self, kind: str, **data: Any) -> None:
        row = {"t": round(time.time(), 3), "scenario": self.scenario, "kind": kind, **data}
        self._log.write(json.dumps(row, default=str) + "\n")
        self._log.flush()

    def request(self, r: Request) -> None:
        self.requests.append(r)
        self.event("request", **{k: v for k, v in asdict(r).items() if k != "scenario"})

    def finding(self, check: str, severity: Severity, message: str, **detail: Any) -> None:
        f = Finding(self.scenario, check, severity, message, detail)
        self.findings.append(f)
        self.event("finding", check=check, severity=severity, message=message, detail=detail)

    def note(self, text: str) -> None:
        self.notes.setdefault(self.scenario, []).append(text)
        self.event("note", text=text)

    def verdict(self, v: Verdict) -> None:
        self.verdicts.append(v)
        self.event("verdict", **asdict(v))

    @contextmanager
    def in_scenario(self, name: str) -> Iterator[None]:
        previous, self.scenario = self.scenario, name
        start = time.monotonic()
        self.event("scenario_start")
        try:
            yield
        finally:
            self.scenario_times[name] = (start, time.monotonic())
            self.event("scenario_end")
            self.scenario = previous

    def close(self) -> None:
        self._log.close()
