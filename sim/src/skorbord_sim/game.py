"""The actors of a simulated game: the host, the phones, and a run that ties them together."""

import asyncio
import contextlib
import json
import secrets
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from skorbord.game import CONTENT
from skorbord.schema import Content

from skorbord_sim.answers import Answer, Book
from skorbord_sim.api import Actor, Sent
from skorbord_sim.net import PROFILES, Network
from skorbord_sim.record import Recorder, Verdict

SIM_PREFIX = "[sim]"


@dataclass
class Submission:
    """An answer a phone sent, as the phone saw it."""

    phone: str
    team_id: str
    challenge_id: str
    answer: Answer
    sent: Sent
    id: str | None = None  # the server's id (None: rejected or never heard back)
    created_at: datetime | None = None


class Ledger:
    """Every game the sim created, so cleanup can finish even after a crash (git-ignored)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def add(self, base_url: str, game_id: str, admin_token: str, title: str) -> None:
        self._append(
            {
                "op": "created",
                "base_url": base_url,
                "game_id": game_id,
                "admin_token": admin_token,
                "title": title,
                "t": time.time(),
            }
        )

    def deleted(self, base_url: str, game_id: str) -> None:
        self._append({"op": "deleted", "base_url": base_url, "game_id": game_id, "t": time.time()})

    def _append(self, row: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def open_games(self, base_url: str | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        games: dict[tuple[str, str], dict[str, Any]] = {}
        for line in self.path.read_text().splitlines():
            row = json.loads(line)
            key = (row["base_url"], row["game_id"])
            if row["op"] == "created":
                games[key] = row
            else:
                games.pop(key, None)
        return [g for g in games.values() if base_url is None or g["base_url"] == base_url]


class Host(Actor):
    game_id = ""

    @property
    def g(self) -> str:
        return f"/api/games/{self.game_id}"

    async def create_game(self, title: str) -> dict[str, Any]:
        sent = await self.send("POST", "/api/games", json={"title": title})
        assert sent.status == 201, f"create game failed: {sent.status}"
        body: dict[str, Any] = sent.json()
        self.game_id = body["game_id"]
        self.headers["X-Admin-Token"] = body["admin_token"]
        admin = await self.get_json(f"{self.g}/admin")
        assert admin is not None, "couldn't read the admin view"
        self.join_code: str = admin["join_code"]
        return body

    async def add_team(self, name: str) -> dict[str, Any]:
        sent = await self.send("POST", f"{self.g}/teams", json={"name": name})
        assert sent.status == 201, f"add team failed: {sent.status}"
        team: dict[str, Any] = sent.json()
        return team

    async def clock(self, action: str, **body: Any) -> Sent:
        return await self.send("POST", f"{self.g}/rounds/{action}", json=body or None)

    async def game(self) -> Any:
        return await self.get_json(self.g)

    async def log(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = await self.get_json(f"{self.g}/judging") or []
        return entries

    async def review(self, submission_id: str, decision: str) -> Sent:
        return await self.send(
            "POST", f"{self.g}/submissions/{submission_id}/review", json={"decision": decision}
        )

    async def adjust(self, team_id: str, points: int, reason: str) -> Sent:
        return await self.send(
            "POST",
            f"{self.g}/adjustments",
            json={"team_id": team_id, "points": points, "reason": reason},
        )


class Phone(Actor):
    """A player's phone: joins, keeps a live connection, refetches on every ping like the app,
    and sends answers."""

    def __init__(self, name: str, base_url: str, net: Network, recorder: Recorder) -> None:
        super().__init__(name, base_url, net, recorder)
        self.player_name = name
        self.session: dict[str, Any] | None = None
        self.team_id = ""
        self.game_id = ""
        self.windows: list[list[float]] = []  # [connected, disconnected] live spells
        self.board: Any = None
        self.mine: list[dict[str, Any]] = []
        self._live: asyncio.Task[None] | None = None
        self._sync: asyncio.Task[None] | None = None
        self._dirty = False

    async def join(self, code: str, team_id: str | None = None, name: str | None = None) -> Sent:
        """Join the game with its code, then (given a team) pick that team, like the app's
        join screen and team picker. Returns the join's reply."""
        # One request id per join, reused on every tap (like the app), so a lost reply
        # doesn't turn the retry into "name taken".
        body = {"name": self.name if name is None else name, "request_id": secrets.token_hex(16)}
        sent = await self.send("POST", f"/api/join/{code}", json=body)
        if sent.status == 201:
            self.session = sent.json()
            self.team_id = self.session["team_id"] or ""
            self.game_id = self.session["game_id"]
            self.headers["Authorization"] = f"Bearer {self.session['token']}"
            if team_id is not None and (await self.pick_team(team_id)).status != 200:
                self.recorder.finding("pick-team", "fail", f"{self.name} couldn't pick a team")
        return sent

    async def pick_team(self, team_id: str) -> Sent:
        """Join or switch to a team (idempotent, so tapping again after a lost reply is safe)."""
        sent = await self.send("PUT", "/api/me/team", json={"team_id": team_id})
        if sent.status == 200:
            self.team_id = team_id
        return sent

    async def start_team(self, name: str) -> Sent:
        sent = await self.send("POST", "/api/me/team", json={"name": name})
        if sent.status == 201:
            self.team_id = sent.json()["team_id"]
        return sent

    # --- live updates -----------------------------------------------------------

    def start_live(self) -> None:
        self._live = asyncio.create_task(self._live_loop(), name=f"live:{self.name}")

    async def _live_loop(self) -> None:
        backoff = 1.0
        while True:
            await self.net.wait_online()
            reader = asyncio.create_task(self._stream())
            try:
                while not reader.done():
                    await asyncio.sleep(0.25)
                    if self.net.is_offline() or self.net.roll(self.net.profile.drop / 20):
                        reader.cancel()  # signal gone (or a silent drop)
            finally:
                if not reader.done():
                    reader.cancel()
                with contextlib.suppress(asyncio.CancelledError, httpx.HTTPError):
                    await reader
            if self.windows and self.windows[-1][1] == 0:
                self.windows[-1][1] = time.monotonic()
            await asyncio.sleep(self.net.rng.uniform(0, backoff))
            backoff = min(backoff * 2, 30)

    async def _stream(self) -> None:
        timeout = httpx.Timeout(10, read=40)
        async with self.client.stream("GET", "/api/events", timeout=timeout) as r:
            event = ""
            async for line in r.aiter_lines():
                if line.startswith("event:"):
                    event = line.removeprefix("event:").strip()
                elif line == "" and event:
                    now = time.monotonic()
                    if event == "hello":
                        self.windows.append([now, 0])
                        self.recorder.live_connects[self.name] = (
                            self.recorder.live_connects.get(self.name, 0) + 1
                        )
                        self.sync()
                    elif event == "changed":
                        self.recorder.live.append((self.recorder.scenario, self.name, now))
                        self.sync()
                    event = ""

    def sync(self) -> None:
        """Refetch what the Play and Board screens show (one refetch at a time, like
        TanStack Query; pings during a refetch trigger one more)."""
        if self._sync is not None and not self._sync.done():
            self._dirty = True
            return
        self._sync = asyncio.create_task(self._refetch())

    async def _refetch(self) -> None:
        while True:
            self._dirty = False
            if not self.game_id:
                return
            g = f"/api/games/{self.game_id}"
            _, board, mine = await asyncio.gather(
                self.get_json(g, tries=2),
                self.get_json(f"{g}/leaderboard", tries=2),
                self.get_json("/api/me/submissions", tries=2),
            )
            if board is not None:
                self.board = board
            if mine is not None:
                self.mine = mine
            if not self._dirty:
                return

    async def stop(self) -> None:
        for task in (self._live, self._sync):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        if self.windows and self.windows[-1][1] == 0:
            self.windows[-1][1] = time.monotonic()
        await self.close()

    # --- answers ----------------------------------------------------------------

    async def answer(self, challenge_id: str, answer: Answer, taps: int = 4) -> Submission:
        request_id = secrets.token_hex(16)  # the same on every tap of this send
        if answer.is_photo:
            files = [
                ("photo", (f"p{i}.jpg", data, "image/jpeg")) for i, data in enumerate(answer.photos)
            ]
            sent = await self.send(
                "POST",
                "/api/submissions/photo",
                data={"challenge_id": challenge_id, "request_id": request_id},
                files=files,
                taps=taps,
                timeout=30,  # the app's photo upload limit
            )
        else:
            sent = await self.send(
                "POST",
                "/api/submissions",
                json={
                    "challenge_id": challenge_id,
                    "answer": answer.text,
                    "request_id": request_id,
                },
                taps=taps,
            )
        sub = Submission(self.name, self.team_id, challenge_id, answer, sent)
        if sent.status == 201:
            body = sent.json()
            sub.id = body["id"]
            sub.created_at = datetime.fromisoformat(body["created_at"])
        self.recorder.event(
            "answer",
            phone=self.name,
            challenge=challenge_id,
            label=answer.label,
            intended=answer.intended,
            status=sent.status,
            tries=sent.tries,
            unknown=sent.unknown,
            id=sub.id,
            detail=(
                sent.response.text[:200]
                if sent.response is not None and sent.status != 201
                else None
            ),
        )
        return sub

    async def hint(self, challenge_id: str) -> Sent:
        return await self.send("POST", "/api/hints", json={"challenge_id": challenge_id})


@dataclass
class Run:
    """One simulated game on the target."""

    name: str
    base_url: str
    recorder: Recorder
    ledger: Ledger
    keep: bool = False
    content: Content = CONTENT
    seed: int = 1
    host: Host | None = None
    teams: list[dict[str, Any]] = field(default_factory=list)
    phones: list[Phone] = field(default_factory=list)
    subs: list[Submission] = field(default_factory=list)
    hints: list[tuple[str, str]] = field(default_factory=list)  # (team_id, challenge_id)
    book: Book | None = None
    witnesses: list[Any] = field(default_factory=list)
    deleted: bool = False
    recorded: set[str] = field(default_factory=set)  # submissions whose verdict is recorded
    untracked: int = 0  # answers stored through raw requests (bad input), not in `subs`

    @property
    def h(self) -> Host:
        assert self.host is not None
        return self.host

    @property
    def b(self) -> Book:
        assert self.book is not None
        return self.book

    async def setup(
        self,
        teams: int,
        per_team: int,
        profiles: Sequence[str] = ("wifi",),
        host_profile: str = "wifi",
        live: bool = True,
    ) -> None:
        self.host = Host(
            "host", self.base_url, Network(PROFILES[host_profile], self.seed), self.recorder
        )
        title = f"{SIM_PREFIX} {self.name}"[:60]
        created = await self.h.create_game(title)
        self.ledger.add(self.base_url, created["game_id"], created["admin_token"], title)
        self.recorder.event("game", id=created["game_id"], title=title)
        self.book = await Book.load(self.content, self.h, self.h.g)
        for note in self.b.notes:
            self.recorder.note(note)
        names = ["Reds", "Blues", "Greens", "Yellows", "Purples", "Oranges", "Teals", "Pinks"]
        for i in range(teams):
            self.teams.append(
                await self.h.add_team(names[i % len(names)] + ("" if i < 8 else str(i)))
            )
        for _ in range(teams * per_team):
            n = len(self.phones)
            profile = PROFILES[profiles[n % len(profiles)]]
            phone = Phone(
                f"P{n + 1:02d}-{profile.name}",
                self.base_url,
                Network(profile, self.seed * 1000 + n),
                self.recorder,
            )
            self.phones.append(phone)
        code = self.h.join_code
        joins = [ph.join(code, self.teams[i // per_team]["id"]) for i, ph in enumerate(self.phones)]
        results = await asyncio.gather(*joins)
        for i, (ph, sent) in enumerate(zip(self.phones, results, strict=True)):
            if sent.status == 409 and sent.unknown:
                # The first join got through but its reply was lost; the retry finds the name
                # taken. A player would pick another name, leaving a ghost on the roster.
                self.recorder.finding(
                    "join-retry",
                    "warn",
                    "a join whose reply was lost can't be retried: 'That name is already "
                    "taken', and the first join stays on the team as a ghost player",
                    phone=ph.name,
                )
                sent = await ph.join(code, self.teams[i // per_team]["id"], f"{ph.name} 2")
            if sent.status != 201:
                self.recorder.finding("join", "fail", f"{ph.name} couldn't join: {sent.status}")
        if live:
            for ph in self.phones:
                ph.start_live()

    def team_phones(self, team_index: int) -> list[Phone]:
        tid = self.teams[team_index]["id"]
        return [p for p in self.phones if p.team_id == tid]

    async def answer(
        self, phone: Phone, challenge_id: str, answer: Answer, taps: int = 4
    ) -> Submission:
        sub = await phone.answer(challenge_id, answer, taps)
        self.subs.append(sub)
        return sub

    async def hint(self, phone: Phone, challenge_id: str) -> None:
        sent = await phone.hint(challenge_id)
        if sent.status == 201:
            self.hints.append((phone.team_id, challenge_id))

    async def start_round(self) -> None:
        sent = await self.h.clock("next")
        assert sent.status == 200, (
            f"start round: {sent.status} {sent.response and sent.response.text}"
        )

    async def end_round(self) -> None:
        sent = await self.h.clock("end")
        assert sent.status == 200, f"end round: {sent.status}"

    async def wait_judged(self, timeout: float = 120) -> list[dict[str, Any]]:
        """Wait until nothing is 'checking' any more; returns the judging log."""
        deadline = time.monotonic() + timeout
        log = await self.h.log()
        while any(e["result"] == "checking" for e in log) and time.monotonic() < deadline:
            await asyncio.sleep(2)
            log = await self.h.log()
        stuck = [e for e in log if e["result"] == "checking"]
        if stuck:
            self.recorder.finding(
                "judging-finishes",
                "fail",
                f"{len(stuck)} answers still 'checking' after {timeout:.0f}s",
                challenges=sorted({e["challenge_id"] for e in stuck}),
            )
        return log

    async def settle(self, overrule: bool = True) -> None:
        """Play the host: decide what waits for them, and (with `overrule`) correct the judge
        where it disagreed with what the answer was meant to be. Records every verdict first."""
        log = await self.wait_judged()
        by_id = {e["submission_id"]: e for e in log}
        for sub in self.subs:
            entry = by_id.get(sub.id or "")
            if entry is None or sub.id in self.recorded:
                continue
            self.recorded.add(entry["submission_id"])
            self.recorder.verdict(
                Verdict(
                    scenario=self.recorder.scenario,
                    challenge_id=sub.challenge_id,
                    answer=sub.answer.text
                    if sub.answer.text is not None
                    else f"[photo] {sub.answer.label}",
                    intended=sub.answer.intended,
                    result=entry["result"],
                    verdict=entry["verdict"],
                    decided_by=entry["decided_by"],
                    reason=entry["reason"],
                )
            )
        if not overrule:
            return
        latest = {(e["team_id"], e["challenge_id"]): e for e in reversed(log)}  # newest wins
        mine = {s.id: s for s in self.subs if s.id}
        for entry in latest.values():
            decided = mine.get(entry["submission_id"])
            if decided is None or decided.answer.host is None or entry["decided_by"] == "host":
                continue
            want = "correct" if decided.answer.host == "approve" else "incorrect"
            if entry["result"] != want:
                sent = await self.h.review(
                    entry["submission_id"], "approved" if want == "correct" else "rejected"
                )
                if sent.status != 200:
                    self.recorder.finding("host-review", "fail", f"review failed: {sent.status}")

    async def finish(self) -> None:
        """End whatever round runs, and start-and-end the rest, until the game is over."""
        for _ in range(len(self.content.rounds) * 2 + 2):
            game = await self.h.game()
            phase = game["clock"]["phase"]
            if phase == "finished":
                return
            await (self.h.clock("end") if phase == "playing" else self.h.clock("next"))
        self.recorder.finding("finish", "fail", "Couldn't bring the game to its end")

    async def close(self) -> None:
        await asyncio.gather(*(p.stop() for p in self.phones))
        for w in self.witnesses:
            await w.close()
        if self.host is None:
            return
        if not self.keep and not self.deleted:
            await self.delete()
        await self.h.close()

    async def delete(self) -> None:
        sent = await self.h.send("DELETE", self.h.g)
        if sent.status in (204, 404):
            self.ledger.deleted(self.base_url, self.h.game_id)
            self.deleted = True
        elif sent.status == 405:
            self.recorder.finding(
                "cleanup",
                "warn",
                "this server can't delete games yet (deploy DELETE /api/games/{id}, then run "
                "make sim-cleanup); the game stays in the ledger",
            )
        else:
            self.recorder.finding("cleanup", "fail", f"Couldn't delete the game: {sent.status}")
