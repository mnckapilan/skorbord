"""Invariants checked against the server once a scenario's game is over (and some mid-round).

The score oracle is written from the rules in docs/ROADMAP.md, not imported from the server's
scoring code, so it can disagree with it.
"""

import json
import math
from collections import defaultdict
from typing import Any

from skorbord.schema import (
    Challenge,
    FirstCorrectChallenge,
    GameFact,
    GuessChallenge,
    ItemChallenge,
    ItemFact,
    PriceHuntChallenge,
)

from skorbord_sim.api import Actor
from skorbord_sim.game import Phone, Run
from skorbord_sim.net import PROFILES, Network

# --- score oracle -----------------------------------------------------------------


def _first_number(text: str | None) -> float | None:
    import re

    found = re.findall(r"\d+(?:\.\d+)?", (text or "").replace(",", ""))
    return float(found[0]) if found else None


def expected_scores(
    run: Run, log: list[dict[str, Any]], adjustments: list[dict[str, Any]]
) -> dict[str, int]:
    """Each team's total, by the rules: latest answer per challenge counts; correct scores
    `points` (10), doubled in a double round; races, guesses and hunts compare teams; hints cost
    `hint_cost`; host adjustments add up."""
    content = run.content
    totals: dict[str, int] = {t["id"]: 0 for t in run.teams}
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for e in log:  # newest first: the first seen is the latest
        latest.setdefault((e["team_id"], e["challenge_id"]), e)
    by_challenge: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in latest.values():
        if e["result"] == "correct":
            by_challenge[e["challenge_id"]].append(e)
    for rnd in content.rounds:
        double = 2 if rnd.double_points else 1
        for c in rnd.challenges:
            for team_id, pts in _challenge_points(run, c, by_challenge.get(c.id, [])).items():
                if team_id in totals:
                    totals[team_id] += pts * double
    for team_id, cid in set(run.hints):
        hinted = content.challenge(cid)
        if hinted is not None and hinted.hint and team_id in totals:
            totals[team_id] -= hinted.hint_cost
    for a in adjustments:
        if a["team_id"] in totals:
            totals[a["team_id"]] += a["points"]
    return totals


def _challenge_points(run: Run, c: Challenge, entries: list[dict[str, Any]]) -> dict[str, int]:
    if not entries:
        return {}
    split = c.points_split if isinstance(c, FirstCorrectChallenge | ItemChallenge) else None
    if split is not None:
        # Finishing order: 1st, 2nd, ...; everyone past the last place gets it; ties share.
        times = [e["created_at"] for e in entries]
        return {
            e["team_id"]: split[min(sum(t < e["created_at"] for t in times), len(split) - 1)]
            for e in entries
        }
    if isinstance(c, GuessChallenge):
        # Catalogue and game facts: the log carries the number the server scored with.
        target = None if isinstance(c.answer, ItemFact | GameFact) else float(c.answer)
        dist: dict[str, float | None] = {}
        for e in entries:
            t = e["value"] if target is None else target
            g = _first_number(e["answer"])
            dist[e["team_id"]] = None if t is None or g is None else abs(g - t)
        known = [d for d in dist.values() if d is not None]
        out = {}
        for team, d in dist.items():
            if d is None:
                out[team] = c.places[-1]
                continue
            place = sum(1 for o in known if o < d)
            out[team] = c.places[place] if place < len(c.places) else 0
        return out
    if isinstance(c, PriceHuntChallenge):
        top = 50 if c.points is None else c.points
        key = "price_gbp" if c.measure == "price" else "value"
        vals = {e["team_id"]: e[key] for e in entries}
        known = [v for v in vals.values() if v is not None and v > 0]
        if not known:
            return {t: min(1, top) for t in vals}
        best = min(known) if c.rank == "lowest" else max(known)
        out = {}
        for team, v in vals.items():
            if v is None or v <= 0:
                out[team] = min(1, top)
            else:
                ratio = best / v if c.rank == "lowest" else v / best
                out[team] = max(min(1, top), math.floor(top * ratio + 0.5))
        return out
    pts = 10 if c.points is None else c.points
    return {e["team_id"]: pts for e in entries}


# --- end-of-game checks -------------------------------------------------------------


async def end_of_game(run: Run) -> None:
    """Run once the game is finished and every answer is decided."""
    rec = run.recorder
    h = run.h
    log = await h.log()
    board = await h.get_json(f"{h.g}/leaderboard")
    recap = await h.get_json(f"{h.g}/recap")
    adjustments = await h.get_json(f"{h.g}/adjustments") or []
    if board is None or recap is None:
        rec.finding("end-views", "fail", "Couldn't read the final board or results")
        return

    # 1. Scores match the rules.
    want = expected_scores(run, log, adjustments)
    got = {t["team_id"]: t["points"] for t in board["teams"]}
    names = {t["id"]: t["name"] for t in run.teams}
    for team_id, points in want.items():
        if got.get(team_id) != points:
            rec.finding(
                "scores-match-rules",
                "fail",
                f"{names[team_id]}: board says {got.get(team_id)}, the rules say {points}",
            )
    rec.event(
        "final_scores",
        board={names.get(k, k): v for k, v in got.items()},
        oracle={names[k]: v for k, v in want.items()},
    )

    # 2. Board, results and each team's own view agree.
    recap_points: dict[str, int] = defaultdict(int)
    recap_entries: dict[tuple[str, str], dict[str, Any]] = {}
    for rnd in recap["rounds"]:
        for ch in rnd["challenges"]:
            for e in ch["entries"]:
                recap_points[e["team_id"]] += e["points"]
                recap_entries[(e["team_id"], ch["challenge_id"])] = e
    hint_cost = {t["team_id"]: t["hint_points"] for t in board["teams"]}
    adjust = {t["team_id"]: t["adjust_points"] for t in board["teams"]}
    for team_id, points in got.items():
        derived = recap_points[team_id] - hint_cost[team_id] + adjust[team_id]
        if derived != points:
            rec.finding(
                "views-agree",
                "fail",
                f"{names.get(team_id)}: board {points}, results add up to {derived}",
            )
    for phone in run.phones:
        if phone.session is None:
            continue
        mine = await phone.get_json("/api/me/submissions")
        if mine is None:
            continue  # kicked, or the game is gone
        for s in mine:
            r = recap_entries.get((phone.team_id, s["challenge_id"]))
            if r is None or (r["result"], r["points"]) != (s["result"], s["points"]):
                rec.finding(
                    "views-agree",
                    "fail",
                    f"{phone.name}: own view of {s['challenge_id']} is "
                    f"{s['result']}/{s['points']}, results say "
                    f"{r and (r['result'], r['points'])}",
                )
        break  # one phone per game is enough; teams are checked via recap above

    # 3. Every answer the phones were told was stored is there; count possible duplicates.
    stored = {e["submission_id"] for e in log}
    acked = [s for s in run.subs if s.id]
    missing = [s for s in acked if s.id not in stored]
    if missing:
        rec.finding("answers-kept", "fail", f"{len(missing)} acknowledged answers are missing")
    unknown = sum(s.sent.unknown for s in run.subs)
    extra = len(log) - len(acked) - run.untracked
    if extra > unknown:
        rec.finding(
            "answers-kept", "fail", f"{extra} answers stored that no phone sent (or knew about)"
        )
    if extra > 0:
        rec.finding(
            "idempotency",
            "warn",
            f"{extra} answers were stored twice: the reply was lost and the player "
            "tapped again (no idempotency key)",
            duplicates=extra,
        )

    # 4. Nothing leaks after the game either (photos are allowed now).
    await leak_scan(run, finished=True)


# --- leaks --------------------------------------------------------------------------


def _secrets(run: Run, round_ids: set[str]) -> dict[str, str]:
    """Strings that must not appear in public views while those rounds aren't over."""
    out: dict[str, str] = {}
    public = json.dumps([r.model_dump() for r in run.content.public().rounds]).casefold()
    for rnd in run.content.rounds:
        if rnd.id not in round_ids:
            continue
        for c in rnd.challenges:
            for label, text in (
                ("hint", c.hint),
                ("solution", c.solution),
                ("criteria", getattr(c, "criteria", None)),
                (
                    "answer",
                    getattr(c, "answer", None)
                    if isinstance(getattr(c, "answer", None), str)
                    else None,
                ),
            ):
                if text and len(text) >= 4 and text.casefold() not in public:
                    out[f"{c.id} {label}"] = text
    return out


async def leak_scan(run: Run, finished: bool = False) -> None:
    """Read every public endpoint as a stranger (and each team's own view) and look for what
    must not be there: answers of rounds still open, other teams' typed answers before their
    round ends, tokens, invite codes, photo URLs."""
    rec = run.recorder
    h = run.h
    game = await h.game()
    if game is None:
        return
    clock = game["clock"]
    started = [r.id for r in run.content.rounds]
    current = clock["round_id"]
    over: set[str] = set()
    if clock["phase"] == "finished":
        over = set(started)
    elif current is not None:
        idx = started.index(current)
        over = set(started[:idx]) | ({current} if clock["phase"] == "break" else set())
    not_over = set(started) - over
    needles = _secrets(run, not_over)
    needles["admin token"] = h.headers["X-Admin-Token"]
    for t in run.teams:
        needles[f"invite {t['name']}"] = t["invite_code"]
    for p in run.phones:
        if p.session:
            needles[f"token {p.name}"] = p.session["token"]
    # Typed answers of rounds not over (distinctive ones only).
    round_of = {c.id: r.id for r in run.content.rounds for c in r.challenges}
    typed = {
        s.answer.text: s
        for s in run.subs
        if s.answer.text and len(s.answer.text) >= 6 and round_of[s.challenge_id] in not_over
    }
    stranger = Actor("stranger", run.base_url, Network(PROFILES["wifi"], 7), rec)
    try:
        bodies = {}
        for path in (h.g, f"{h.g}/leaderboard", f"{h.g}/recap", f"{h.g}/gallery"):
            r = await stranger.get(path)
            if r is not None and r.status_code == 200:
                bodies[path] = r.text
        for t in run.teams:
            r = await stranger.get(f"/api/join/{t['invite_code']}")
            if r is not None and r.status_code == 200:
                bodies[f"join {t['name']}"] = r.text.replace(t["invite_code"], "")
        for where, body in bodies.items():
            low = body.casefold()
            for what, needle in needles.items():
                if needle.casefold() in low:
                    rec.finding("no-leaks", "fail", f"{what} visible in public {where}")
            for text, s in typed.items():
                if text.casefold() in low:
                    rec.finding(
                        "no-leaks",
                        "fail",
                        f"{s.phone}'s typed answer to {s.challenge_id} is public in {where}",
                    )
            if not finished and "/photos/" in body:
                rec.finding("no-leaks", "fail", f"a photo URL is public in {where} before the end")
        # A team's own view must never show another team's answers or photos.
        seen_teams: set[str] = set()
        for phone in run.phones:
            if phone.session is None or phone.team_id in seen_teams:
                continue
            seen_teams.add(phone.team_id)
            r = await phone.get("/api/me/submissions")
            if r is None or r.status_code != 200:
                continue
            for s in r.json():
                if s["player_id"] not in {
                    p.session["player_id"]
                    for p in run.phones
                    if p.session and p.team_id == phone.team_id
                }:
                    rec.finding("no-leaks", "fail", f"{phone.name} sees another team's answer")
            body = r.text.casefold()
            own = {(s.answer.text or "").casefold() for s in run.subs if s.team_id == phone.team_id}
            for text, s in typed.items():
                if (
                    s.team_id != phone.team_id
                    and text.casefold() not in own
                    and text.casefold() in body
                ):
                    rec.finding("no-leaks", "fail", f"{phone.name} sees {s.phone}'s answer")
    finally:
        await stranger.close()


async def mid_round(run: Run) -> None:
    """While a round runs: answers revealed at the end stay hidden (on the board and in the
    team's own view), and nothing leaks."""
    rec = run.recorder
    reveal_end = {c.id for c in run.content.challenges() if c.reveal_mode == "end"}
    board = await run.h.get_json(f"{run.h.g}/leaderboard")
    if board:
        for ch in board["challenges"]:
            if ch["challenge_id"] in reveal_end:
                for a in ch["answers"]:
                    if a["result"] != "hidden" or a["points"] != 0:
                        rec.finding(
                            "reveal-at-end",
                            "fail",
                            f"board shows {a['result']} for {ch['challenge_id']} mid-round",
                        )
    for phone in run.phones[:: max(1, len(run.phones) // 4)]:
        mine = await phone.get_json("/api/me/submissions")
        for s in mine or []:
            if s["challenge_id"] in reveal_end and s["result"] not in ("hidden", "checking"):
                rec.finding(
                    "reveal-at-end",
                    "fail",
                    f"{phone.name} sees {s['result']} for {s['challenge_id']} mid-round",
                )
    await leak_scan(run)


# --- live updates -----------------------------------------------------------------


def live_latency(run: Run, phones: list[Phone]) -> dict[str, Any]:
    """For each successful mutation, how long until each connected phone got a ping."""
    rec = run.recorder
    scen = rec.scenario
    pings: dict[str, list[float]] = defaultdict(list)
    for s, name, t in rec.live:
        if s == scen:
            pings[name].append(t)
    mutations = [
        r
        for r in rec.requests
        if r.scenario == scen
        and r.mutation
        and r.status
        and r.status < 400
        and r.route != "/api/games/{id}"
    ]
    delays: list[float] = []
    missed = 0
    for m in mutations:
        done = m.sent + m.ms / 1000
        for p in phones:
            # Only phones connected from before the request until 15 s after it.
            if not any(a <= m.sent and (b == 0 or b >= done + 15) for a, b in p.windows):
                continue
            nxt = next((t for t in pings[p.name] if t >= m.sent), None)
            if nxt is None or nxt - m.sent > 15:
                missed += 1
            else:
                delays.append(nxt - m.sent)
    delays.sort()
    stats = {
        "mutations": len(mutations),
        "samples": len(delays),
        "missed": missed,
        "p50_ms": round(delays[len(delays) // 2] * 1000) if delays else None,
        "p95_ms": round(delays[int(len(delays) * 0.95)] * 1000) if delays else None,
        "max_ms": round(delays[-1] * 1000) if delays else None,
    }
    if missed:
        rec.finding(
            "live-updates",
            "fail",
            f"{missed} times a connected phone got no ping within 15 s of a change",
        )
    rec.event("live_latency", **stats)
    return stats
