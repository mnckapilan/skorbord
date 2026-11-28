"""The scenarios: each creates its own game, plays it, checks it, and deletes it."""

import asyncio
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from skorbord.game import CONTENT

from skorbord_sim import checks, images
from skorbord_sim.answers import Answer
from skorbord_sim.api import Sent
from skorbord_sim.game import Ledger, Phone, Run, Submission
from skorbord_sim.net import PROFILES, Network
from skorbord_sim.record import Recorder
from skorbord_sim.witness import Witnesses

WARMUP = [c.id for c in CONTENT.rounds[0].challenges]
MAIN = [c.id for c in CONTENT.rounds[1].challenges]
ROUND_OF = {c.id: r.id for r in CONTENT.rounds for c in r.challenges}


@dataclass
class Ctx:
    base_url: str
    recorder: Recorder
    ledger: Ledger
    keep: bool
    witnesses: int
    shots: Path
    seed: int

    def run(self, name: str) -> Run:
        return Run(name, self.base_url, self.recorder, self.ledger, keep=self.keep, seed=self.seed)


Pick = Callable[[int, str], Answer | None]


# --- helpers ----------------------------------------------------------------------------


async def think(phone: Phone, lo: float = 0.2, hi: float = 1.5) -> None:
    await asyncio.sleep(phone.net.rng.uniform(lo, hi))


async def team_plays(run: Run, team: int, cids: Iterable[str], pick: Pick) -> None:
    """The team splits the challenges between its phones; each phone works through its share."""
    phones = run.team_phones(team)
    if not phones:
        return
    shares: dict[int, list[str]] = defaultdict(list)
    for i, cid in enumerate(cids):
        shares[i % len(phones)].append(cid)

    async def go(phone: Phone, mine: list[str]) -> None:
        for cid in mine:
            await think(phone)
            answer = pick(team, cid)
            if answer is not None:
                await run.answer(phone, cid, answer)

    await asyncio.gather(*(go(phones[i], mine) for i, mine in shares.items()))


async def everyone_plays(run: Run, cids: list[str], pick: Pick) -> None:
    await asyncio.gather(*(team_plays(run, t, cids, pick) for t in range(len(run.teams))))


def expect(
    run: Run, got: Sent | Submission | httpx.Response | int | None, want: set[int], what: str
) -> bool:
    if isinstance(got, Submission):
        status = got.sent.status
    elif isinstance(got, Sent):
        status = got.status
    elif isinstance(got, httpx.Response):
        status = got.status_code
    else:
        status = got
    if status in want:
        return True
    detail = ""
    if isinstance(got, Submission) and got.sent.response is not None:
        detail = got.sent.response.text[:200]
    elif isinstance(got, Sent) and got.response is not None:
        detail = got.response.text[:200]
    run.recorder.finding(
        "expected-status", "fail", f"{what}: got {status}, expected {sorted(want)}", body=detail
    )
    return False


def right_for(run: Run, players: int) -> Pick:
    return lambda team, cid: run.b.right(cid, variant=team, players=players)


async def wait_result(run: Run, sub: Submission, timeout: float = 90) -> str | None:
    """Wait for the host log to decide this submission (anything but 'checking')."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for e in await run.h.log():
            if e["submission_id"] == sub.id and e["result"] != "checking":
                return str(e["result"])
        await asyncio.sleep(1.5)
    return None


async def add_witnesses(ctx: Ctx, run: Run, profile: str) -> Witnesses | None:
    if ctx.witnesses <= 0:
        return None
    ws = Witnesses(ctx.base_url, ctx.recorder, ctx.shots)
    try:
        await ws.start()
        for i in range(ctx.witnesses):
            team = run.teams[i % len(run.teams)]
            run.witnesses.append(
                await ws.phone(f"Browser {i + 1}", run.h.join_code, team["name"], profile)
            )
    except Exception as e:  # browsers missing: carry on with the bots alone
        ctx.recorder.finding("browser-phones", "warn", f"Browser phones unavailable: {e}"[:300])
        await ws.stop()
        return None
    return ws


async def check_witnesses(run: Run) -> None:
    board = await run.h.get_json(f"{run.h.g}/leaderboard")
    if not board or not run.witnesses:
        return
    expected = {t["name"]: t["points"] for t in board["teams"]}
    await asyncio.gather(*(w.check_board(expected) for w in run.witnesses))


async def converge(run: Run, timeout: float = 45) -> None:
    """Every phone's last-fetched board must match the server's once things calm down."""
    board = await run.h.get_json(f"{run.h.g}/leaderboard")
    if not board:
        return
    want = {t["team_id"]: t["points"] for t in board["teams"]}
    deadline = time.monotonic() + timeout
    lagging: list[str] = []
    while time.monotonic() < deadline:
        lagging = [
            p.name
            for p in run.phones
            if p.session
            and (p.board is None or {t["team_id"]: t["points"] for t in p.board["teams"]} != want)
        ]
        if not lagging:
            break
        await asyncio.sleep(2)
    if lagging:
        run.recorder.finding(
            "phones-converge",
            "fail",
            f"{len(lagging)} phones still show an old board {timeout:.0f}s after "
            "the last change (live updates only, no manual refresh)",
            phones=lagging[:10],
        )


async def wrap_up(run: Run, overrule: bool = True) -> None:
    """End the game, let the host decide what's left, then run every end-of-game check."""
    await run.finish()
    await run.settle(overrule=overrule)
    await checks.end_of_game(run)
    checks.live_latency(run, run.phones)


# --- scenarios ----------------------------------------------------------------------------


async def happy(ctx: Ctx) -> None:
    """3 teams of 4 on good Wi-Fi play the whole game right, with a hint and host points."""
    run = ctx.run("happy path")
    ws = None
    try:
        await run.setup(teams=3, per_team=4)
        ws = await add_witnesses(ctx, run, "store-4g")
        players = len(run.phones) + len(run.witnesses)
        await run.start_round()
        await everyone_plays(run, WARMUP, right_for(run, players))
        await checks.mid_round(run)
        await run.end_round()
        await run.settle()
        await run.start_round()
        await run.hint(run.team_phones(1)[0], "palindrome")
        await everyone_plays(run, MAIN, right_for(run, players))
        expect(
            run, await run.h.adjust(run.teams[2]["id"], 30, "Best team spirit"), {201}, "adjust +30"
        )
        expect(run, await run.h.adjust(run.teams[0]["id"], -10, "Too loud"), {201}, "adjust -10")
        await checks.mid_round(run)
        await wrap_up(run)
        await converge(run)
        await check_witnesses(run)
    finally:
        await run.close()
        if ws:
            await ws.stop()


async def changing_answers(ctx: Ctx) -> None:
    """Wrong then right, right then wrong, changing a locked answer, changing one still being
    checked, and borderline answers for the judge."""
    run = ctx.run("changing answers")
    try:
        await run.setup(teams=4, per_team=3)
        b = run.b
        a0, a1, a2, a3 = (run.team_phones(i)[0] for i in range(4))
        await run.start_round()
        # Wrong, then right: the latest counts.
        s = await run.answer(a0, "warmup-store", b.wrong("warmup-store"))
        expect(run, s, {201}, "wrong answer")
        await wait_result(run, s)
        expect(
            run,
            await run.answer(a0, "warmup-store", b.right("warmup-store")),
            {201},
            "change to right",
        )
        # Right, then wrong: also allowed (questions never lock).
        expect(run, await run.answer(a1, "warmup-store", b.right("warmup-store")), {201}, "right")
        expect(
            run,
            await run.answer(a1, "warmup-store", b.wrong("warmup-store", 1)),
            {201},
            "change to wrong",
        )
        # A find: wrong photo, judged, then the right one, then it's locked.
        s = await run.answer(a2, "warmup-logo", b.wrong("warmup-logo"))
        if expect(run, s, {201}, "wrong logo"):
            result = await wait_result(run, s)
            run.recorder.note(f"wrong logo photo judged: {result}")
            if result == "incorrect":
                s = await run.answer(a2, "warmup-logo", b.right("warmup-logo"))
                if (
                    expect(run, s, {201}, "logo after a wrong one")
                    and await wait_result(run, s) == "correct"
                ):
                    again = await run.answer(a2, "warmup-logo", b.right("warmup-logo", 1))
                    expect(run, again, {409}, "changing a find that counts")
        # Changing an answer while it's still being checked.
        first = await run.answer(a3, "warmup-logo", b.right("warmup-logo"))
        second = await run.answer(run.team_phones(3)[1], "warmup-logo", b.right("warmup-logo", 2))
        if expect(run, first, {201}, "logo"):
            expect(run, second, {409}, "a second photo while the first is checked")
        # Several guesses: the latest counts.
        for g in ("5", "10", "12"):
            expect(
                run,
                await run.answer(a0, "warmup-players", Answer(f"guess {g}", "correct", text=g)),
                {201},
                "guess",
            )
        # Borderline answers, each judged before the next (the judge table in the report).
        for fuzzy in b.fuzzy("warmup-store"):
            s = await run.answer(a3, "warmup-store", fuzzy)
            if expect(run, s, {201}, f"fuzzy {fuzzy.text!r}"):
                await wait_result(run, s)
        await checks.mid_round(run)
        await run.end_round()
        await run.settle(overrule=False)
        await run.start_round()
        for fuzzy in b.fuzzy("kallax-aisle"):
            s = await run.answer(a1, "kallax-aisle", fuzzy)
            if expect(run, s, {201}, f"fuzzy {fuzzy.text!r}"):
                await wait_result(run, s)
        # An item: wrong item, then a valid one, then locked.
        s = await run.answer(a2, "soft-toy", b.wrong("soft-toy"))
        if expect(run, s, {201}, "wrong item") and await wait_result(run, s, 120) == "incorrect":
            s = await run.answer(a2, "soft-toy", b.right("soft-toy"))
            if expect(run, s, {201}, "valid item") and await wait_result(run, s, 120) == "correct":
                expect(
                    run,
                    await run.answer(a2, "soft-toy", b.right("soft-toy", 1)),
                    {409},
                    "changing an item that counts",
                )
        await wrap_up(run, overrule=False)
    finally:
        await run.close()


async def races(ctx: Ctx) -> None:
    """Teams racing for the same find at the same instant; teammates colliding."""
    run = ctx.run("races and collisions")
    try:
        await run.setup(teams=3, per_team=4)
        b = run.b
        await run.start_round()
        # Four teammates send different answers to the same question at the same instant.
        team0 = run.team_phones(0)
        texts = ["Croydon", "IKEA Croydon", "croydon store", "Wembley"]
        subs = await asyncio.gather(
            *(
                run.answer(p, "warmup-store", Answer(f"collide {t}", "unknown", text=t))
                for p, t in zip(team0, texts, strict=True)
            )
        )
        ok = [s for s in subs if s.sent.status == 201]
        run.recorder.note(
            f"4 teammates at once on a question: {len(ok)} accepted, "
            f"{[s.sent.status for s in subs]}"
        )
        # Four teammates send a photo for the same find at once: only one may be accepted.
        team1 = run.team_phones(1)
        subs = await asyncio.gather(
            *(run.answer(p, "warmup-logo", b.right("warmup-logo", i)) for i, p in enumerate(team1))
        )
        accepted = [s for s in subs if s.sent.status == 201]
        if len(accepted) != 1:
            run.recorder.finding(
                "one-answer-at-a-time",
                "fail",
                f"{len(accepted)} of 4 simultaneous photos accepted for a find",
            )
        # All teams race for the same find (and send a selfie) at the same instant.
        await asyncio.gather(
            *(
                run.answer(run.team_phones(t)[2], "warmup-logo", b.right("warmup-logo", t))
                for t in (0, 2)
            ),
            *(
                run.answer(run.team_phones(t)[3], "warmup-selfie", b.right("warmup-selfie", t))
                for t in range(3)
            ),
        )
        # Everyone guesses the same number: they share the place.
        await asyncio.gather(
            *(
                run.answer(
                    run.team_phones(t)[1],
                    "warmup-players",
                    Answer("same guess", "correct", text="11"),
                )
                for t in range(3)
            )
        )
        await run.end_round()
        await run.settle()
        await run.start_round()
        for cid in ("palindrome", "starts-with-z", "long-name"):
            await asyncio.gather(
                *(run.answer(run.team_phones(t)[t % 4], cid, b.right(cid, 0)) for t in range(3))
            )
        await wrap_up(run)
    finally:
        await run.close()


async def host_chaos(ctx: Ctx) -> None:
    """The host changing things while people play: kicks, moving players, deleted teams,
    more time, ending a round while photos are being judged, point adjustments."""
    run = ctx.run("host chaos")
    try:
        await run.setup(teams=3, per_team=3)
        h, b, rec = run.h, run.b, run.recorder

        def net(i: int) -> Network:
            return Network(PROFILES["wifi"], 500 + i)

        # Same name, four phones, same instant: exactly one gets it.
        extra = [Phone(f"Sam-{i}", run.base_url, net(i), rec) for i in range(4)]
        code = h.join_code
        sents = await asyncio.gather(*(p.join(code, run.teams[0]["id"], "Sam") for p in extra))
        codes = sorted(s.status or 0 for s in sents)
        if codes.count(201) != 1:
            rec.finding("unique-names", "fail", f"4 joins as 'Sam' at once: {codes}")
        # Late arrivals self-organise: two race to start the same team name (one wins, the
        # other joins it), a third joins a team while the host moves him somewhere else.
        late = [Phone(f"Late-{i}", run.base_url, net(10 + i), rec) for i in range(3)]
        for p in late:
            expect(run, await p.join(code), {201}, "joining without a team")
        started = await asyncio.gather(*(p.start_team("Latecomers") for p in late[:2]))
        rec.note(f"two players starting 'Latecomers' at once: {[s.status for s in started]}")
        if sorted(s.status or 0 for s in started) != [201, 409]:
            rec.finding("team-names", "fail", f"racing team starts: {[s.status for s in started]}")
        latecomers = next(p.team_id for p in late[:2] if p.team_id)
        loser = next(p for p in late[:2] if not p.team_id)
        expect(run, await loser.pick_team(latecomers), {200}, "joining the team that won")
        assert late[2].session is not None
        moved, picked = await asyncio.gather(
            h.send(
                "PUT",
                f"{h.g}/players/{late[2].session['player_id']}/team",
                json={"team_id": run.teams[1]["id"]},
            ),
            late[2].pick_team(run.teams[2]["id"]),
        )
        expect(run, moved, {200}, "host moving a player")
        expect(run, picked, {200}, "player picking a team as the host moves them")
        roster = {t["id"]: [p["name"] for p in t["players"]] for t in (await h.game())["teams"]}
        where = [tid for tid, names in roster.items() if late[2].name in names]
        if len(where) != 1:
            rec.finding("team-moves", "fail", f"{late[2].name} is in {len(where)} teams")
        late[2].team_id = where[0] if where else ""
        # Kicking: a player without answers can go; they can't play afterwards.
        kicked = run.team_phones(2)[2]
        assert kicked.session is not None
        expect(
            run,
            await h.send("DELETE", f"{h.g}/players/{kicked.session['player_id']}"),
            {204},
            "kick",
        )
        await run.start_round()
        expect(
            run,
            await run.answer(kicked, "warmup-store", b.right("warmup-store")),
            {401},
            "a kicked player answering",
        )
        kicked.session = None
        # A player with answers can't be kicked.
        p0 = run.team_phones(0)[0]
        await run.answer(p0, "warmup-store", b.right("warmup-store"))
        assert p0.session is not None
        expect(
            run,
            await h.send("DELETE", f"{h.g}/players/{p0.session['player_id']}"),
            {409},
            "kicking a player with answers",
        )
        # A spare team, deleted mid-round; a team with players can't be.
        spare = await h.add_team("Spare")
        expect(
            run, await h.send("DELETE", f"{h.g}/teams/{spare['id']}"), {204}, "delete empty team"
        )
        expect(
            run,
            await h.send("DELETE", f"{h.g}/teams/{run.teams[0]['id']}"),
            {409},
            "delete a team with players",
        )
        # More time while people answer.
        before = (await h.game())["clock"]["deadline"]
        play = asyncio.create_task(
            everyone_plays(run, ["warmup-players", "warmup-selfie"], right_for(run, 13))
        )
        expect(run, await h.clock("extend", minutes=5), {200}, "extend")
        await play
        after_deadline = (await h.game())["clock"]["deadline"]
        delta = (
            datetime.fromisoformat(after_deadline) - datetime.fromisoformat(before)
        ).total_seconds()
        if abs(delta - 300) > 1:
            rec.finding("extend", "fail", f"+5 min moved the deadline by {delta:.0f}s")
        expect(run, await h.clock("next"), {409}, "start a round while one runs")
        # End the round while photos are being judged: they still count.
        inflight = await asyncio.gather(
            *(
                run.answer(run.team_phones(t)[1], "warmup-logo", b.right("warmup-logo", t))
                for t in range(3)
            )
        )
        await run.end_round()
        late_subs = await asyncio.gather(
            *(
                run.answer(run.team_phones(t)[0], "warmup-store", b.right("warmup-store"), taps=1)
                for t in range(3)
            )
        )
        for s in late_subs:
            expect(run, s, {409}, "answering after the round ended")
        expect(run, await h.clock("end"), {409}, "end a round that isn't running")
        for s in inflight:
            if s.id:
                result = await wait_result(run, s)
                if result == "checking" or result is None:
                    rec.finding(
                        "judged-after-end", "fail", "a photo sent before the end was never judged"
                    )
        # Point adjustments, one undone.
        first = await h.adjust(run.teams[0]["id"], 30, "Helping another team")
        await h.adjust(run.teams[0]["id"], -20, "Running in the store")
        if expect(run, first, {201}, "adjust"):
            expect(
                run,
                await h.send("DELETE", f"{h.g}/adjustments/{first.json()['id']}"),
                {204},
                "undo",
            )
        board = await h.get_json(f"{h.g}/leaderboard")
        t0 = next(t for t in board["teams"] if t["team_id"] == run.teams[0]["id"])
        if t0["adjust_points"] != -20:
            rec.finding(
                "adjustments", "fail", f"after undo the host points are {t0['adjust_points']}"
            )
        await run.settle()
        await run.start_round()
        await everyone_plays(
            run, ["kallax-aisle", "cheapest-price", "frakta-stock"], right_for(run, 13)
        )
        await wrap_up(run)
        for p in [*extra, *late]:
            await p.close()
    finally:
        await run.close()


async def bad_input(ctx: Ctx) -> None:
    """Everything a phone shouldn't send, and what the server says back."""
    run = ctx.run("bad input")
    try:
        await run.setup(teams=2, per_team=2, live=False)
        p = run.team_phones(0)[0]
        h = run.h
        rec = run.recorder
        await run.start_round()

        async def text(cid: str, answer: str) -> int | None:
            r = await p.request(
                "POST",
                "/api/submissions",
                mutation=True,
                json={"challenge_id": cid, "answer": answer},
            )
            return None if r is None else r.status_code

        async def photo(cid: str, files: list[bytes], mime: str = "image/jpeg") -> int | None:
            r = await p.request(
                "POST",
                "/api/submissions/photo",
                mutation=True,
                data={"challenge_id": cid},
                files=[("photo", (f"{i}.jpg", f, mime)) for i, f in enumerate(files)],
                timeout=60,
            )
            return None if r is None else r.status_code

        async def hint(cid: str) -> int | None:
            r = await p.request("POST", "/api/hints", mutation=True, json={"challenge_id": cid})
            return None if r is None else r.status_code

        jpeg = images.plain(3)
        cases: list[tuple[str, Awaitable[int | None], set[int]]] = [
            ("blank answer", text("warmup-store", "   "), {422}),
            ("201 characters", text("warmup-store", "x" * 201), {422}),
            ("guess in words", text("warmup-players", "about twelve"), {422}),
            ("guess with a thousands comma", text("warmup-players", "1,200"), {201}),
            ("text for a photo challenge", text("warmup-logo", "a logo"), {409}),
            ("photo for a question", photo("warmup-store", [jpeg]), {409}),
            ("unknown challenge", text("no-such-thing", "x"), {404}),
            ("challenge of a later round", text("kallax-aisle", "aisle 1"), {409}),
            ("photo over 10 MB", photo("warmup-selfie", [images.TOO_BIG]), {413}),
            ("five photos", photo("warmup-selfie", [jpeg] * 5), {413}),
            ("a PDF", photo("warmup-selfie", [images.NOT_AN_IMAGE]), {415}),
            ("a PNG", photo("warmup-selfie", [images.png()]), {201}),
            ("two photos for one", photo("warmup-selfie", [jpeg, jpeg]), {422, 201}),
            ("hint without one", hint("warmup-store"), {404}),
        ]
        for what, call, want in cases:
            status = await call
            run.untracked += status == 201
            expect(run, status, want, what)
            rec.event("bad_input", case=what, status=status)
        # 200 characters, emoji, a broken JPEG: accepted, and judged without crashing.
        long_sub = await run.answer(
            p, "warmup-store", Answer("200 chars", "incorrect", text="Croy" + "o" * 196)
        )
        expect(run, long_sub, {201}, "200 characters")
        broken = await run.answer(
            run.team_phones(1)[0],
            "warmup-logo",
            Answer("broken JPEG", "incorrect", photos=(images.TRUNCATED_JPEG,)),
        )
        expect(run, broken, {201}, "a broken JPEG")
        if broken.id:
            rec.note(f"broken JPEG judged as: {await wait_result(run, broken)}")
        # Auth.
        anon = await p.request(
            "POST",
            "/api/submissions",
            headers={"Authorization": ""},
            json={"challenge_id": "warmup-store", "answer": "x"},
        )
        expect(run, anon, {401}, "answer without a token")
        bad = await p.request(
            "POST",
            "/api/submissions",
            headers={"Authorization": "Bearer nope"},
            json={"challenge_id": "warmup-store", "answer": "x"},
        )
        expect(run, bad, {401}, "answer with a wrong token")
        as_player = await p.request("POST", f"{h.g}/rounds/end")
        expect(run, as_player, {403}, "a player ending the round")
        r = await p.request("DELETE", h.g)
        expect(run, r, {403}, "a player deleting the game")
        # Host input limits.
        expect(run, await h.clock("extend", minutes=31), {422}, "extend by 31 min")
        expect(run, await h.adjust(run.teams[0]["id"], 0, "none"), {422}, "adjust 0")
        expect(run, await h.adjust(run.teams[0]["id"], 501, "lots"), {422}, "adjust 501")
        # Joining badly.
        j = Phone("joiner", run.base_url, Network(PROFILES["wifi"], 99), rec)
        for name, want_code in (("", 422), ("x" * 31, 422), ("Ünïcødé 🎉", 201)):
            expect(
                run,
                await j.join(h.join_code, run.teams[0]["id"], name),
                {want_code},
                f"join as {name[:10]!r}",
            )
        r = await j.request("POST", "/api/join/not-a-code", json={"name": "Zed"})
        expect(run, r, {404}, "join with a bad link")
        await run.finish()
        expect(
            run,
            await run.answer(p, "warmup-store", Answer("too late", "incorrect", text="x"), taps=1),
            {409},
            "answering after the game",
        )
        expect(
            run,
            await Phone("latecomer", run.base_url, Network(PROFILES["wifi"], 98), rec).join(
                h.join_code
            ),
            {409},
            "joining after the game",
        )
        await run.settle()
        await checks.end_of_game(run)
        await j.close()
    finally:
        await run.close()


async def bad_network(ctx: Ctx) -> None:
    """20 phones on mixed connections (4G, weak, flapping, lost replies) play the whole game."""
    run = ctx.run("bad network, 20 phones")
    ws = None
    try:
        profiles = ("store-4g", "weak", "flapping", "lost-response", "wifi")
        await run.setup(teams=5, per_team=4, profiles=profiles, host_profile="store-4g")
        ws = await add_witnesses(ctx, run, "weak")
        players = len(run.phones) + len(run.witnesses)
        await run.start_round()
        await everyone_plays(run, WARMUP, right_for(run, players))
        await run.end_round()
        await run.settle()
        await run.start_round()
        await everyone_plays(run, MAIN, right_for(run, players))
        await wrap_up(run)
        await converge(run, 60)
        await check_witnesses(run)
        dropped = {p.name: dict(p.net.stats) for p in run.phones}
        run.recorder.event("network_stats", phones=dropped)
        run.recorder.note(
            "network faults injected: "
            + ", ".join(
                f"{k} {sum(s[k] for s in dropped.values())}"
                for k in ("dropped", "lost_responses", "offline_refusals")
            )
        )
    finally:
        await run.close()
        if ws:
            await ws.stop()


async def reconnect_storm(ctx: Ctx) -> None:
    """All 20 phones lose signal together while the host acts, then come back at once and
    send their answers in the same second."""
    run = ctx.run("reconnect storm")
    try:
        await run.setup(teams=5, per_team=4)
        await run.start_round()
        await asyncio.sleep(2)
        for p in run.phones:
            p.net.go_offline(15)
        await run.h.adjust(run.teams[0]["id"], 20, "While you were away")
        await run.h.clock("extend", minutes=5)
        await asyncio.sleep(15.5)
        t0 = time.monotonic()
        burst = await asyncio.gather(
            *(
                run.answer(p, cid, run.b.right(cid, i % 5, players=20))
                for i, p in enumerate(run.phones)
                for cid in [WARMUP[i % len(WARMUP)]]
            )
        )
        took = time.monotonic() - t0
        ok = sum(1 for s in burst if s.sent.status == 201)
        run.recorder.note(
            f"burst of {len(burst)} answers after reconnecting: {ok} accepted "
            f"in {took:.1f}s; statuses {sorted({s.sent.status or 0 for s in burst})}"
        )
        await asyncio.sleep(10)
        reconnected = sum(1 for p in run.phones if p.windows and p.windows[-1][0] > t0 - 1)
        if reconnected < len(run.phones):
            run.recorder.finding(
                "live-reconnect",
                "fail",
                f"only {reconnected}/{len(run.phones)} phones reconnected live updates",
            )
        await converge(run)
        await wrap_up(run)
    finally:
        await run.close()


async def photo_judging(ctx: Ctx) -> None:
    """Price tags the judge must read: blurry (retake), a price that disagrees with the
    catalogue (host), a valid one, and the two-photo hunts."""
    run = ctx.run("photo judging")
    try:
        await run.setup(teams=2, per_team=2)
        b = run.b
        p, q = run.team_phones(0)[0], run.team_phones(1)[0]
        await run.start_round()
        await run.answer(p, "warmup-logo", b.right("warmup-logo"))
        await run.answer(q, "warmup-logo", b.wrong("warmup-logo"))
        await run.end_round()
        await run.start_round()
        blurry = b.blurry("cheapest-lamp")
        if blurry:
            s = await run.answer(p, "cheapest-lamp", blurry)
            result = await wait_result(run, s, 120)
            if result != "retake":
                run.recorder.finding(
                    "retake", "warn", f"a blurry tag was judged {result}, not retake"
                )
            s = await run.answer(p, "cheapest-lamp", b.right("cheapest-lamp"))
            expect(run, s, {201}, "a clear tag after a blurry one")
        mis = b.mispriced("cheapest-lamp")
        if mis:
            await run.answer(q, "cheapest-lamp", mis)
        for cid in (
            "dearest-seat",
            "biggest-saving",
            "cheapest-christmas",
            "soft-toy",
            "palindrome",
        ):
            await asyncio.gather(
                run.answer(p, cid, b.right(cid, 0)),
                run.answer(
                    q, cid, b.wrong(cid) if cid in ("soft-toy", "palindrome") else b.right(cid, 1)
                ),
            )
        await wrap_up(run)
    finally:
        await run.close()


async def deadline(ctx: Ctx) -> None:
    """(Slow: waits for the 10-minute warm-up to run out.) Answers around the deadline."""
    run = ctx.run("deadline")
    try:
        await run.setup(teams=2, per_team=4)
        await run.start_round()
        game = await run.h.game()
        clock = game["clock"]
        deadline_at = datetime.fromisoformat(clock["deadline"])
        skew = datetime.fromisoformat(clock["server_now"]).timestamp() - time.time()
        phones = run.phones
        offsets = (-3.0, -1.0, -0.3, 0.3, 1.0, 3.0)

        async def at(offset: float, phone: Phone) -> tuple[float, Submission]:
            wait = deadline_at.timestamp() + offset - (time.time() + skew)
            await asyncio.sleep(max(0, wait))
            return offset, await run.answer(
                phone, "warmup-selfie", run.b.right("warmup-selfie"), taps=1
            )

        results = await asyncio.gather(*(at(o, phones[i]) for i, o in enumerate(offsets)))
        for offset, sub in results:
            if offset <= -1 and sub.sent.status != 201:
                run.recorder.finding(
                    "deadline", "fail", f"sent {-offset}s before the end: {sub.sent.status}"
                )
            if offset >= 1 and sub.sent.status == 201:
                run.recorder.finding(
                    "deadline", "fail", f"sent {offset}s after the end but accepted"
                )
            if sub.created_at and sub.created_at >= deadline_at:
                run.recorder.finding("deadline", "fail", "an answer stored at/after the deadline")
            run.recorder.event("deadline_case", offset=offset, status=sub.sent.status)
        await wrap_up(run)
    finally:
        await run.close()


Scenario = Callable[[Ctx], Awaitable[None]]
SCENARIOS: dict[str, Scenario] = {
    "happy": happy,
    "changing-answers": changing_answers,
    "races": races,
    "host-chaos": host_chaos,
    "bad-input": bad_input,
    "photo-judging": photo_judging,
    "bad-network": bad_network,
    "reconnect-storm": reconnect_storm,
    "deadline": deadline,
}
SLOW = {"deadline"}
DEFAULT = [n for n in SCENARIOS if n not in SLOW]

_ = Any  # re-exported for type hints in callers
