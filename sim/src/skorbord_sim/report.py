"""The run's report: a Markdown summary next to the raw JSONL log."""

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from skorbord_sim.record import Recorder

ICON = {"fail": "❌", "warn": "⚠️", "info": "ℹ️"}


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * q))]


def write(rec: Recorder, target: str, scenarios: list[str], path: Path) -> str:
    lines = [f"# Skorbord simulation: {target}", ""]
    fails = [f for f in rec.findings if f.severity == "fail"]
    warns = [f for f in rec.findings if f.severity == "warn"]
    lines += [
        f"Scenarios: {', '.join(scenarios)}  ",
        f"Requests: {len(rec.requests)}, failures: {len(fails)}, warnings: {len(warns)}",
        "",
        "## Scenarios",
        "",
        "| Scenario | Result | Time | Requests | Notes |",
        "|---|---|---|---|---|",
    ]
    by_scen = defaultdict(list)
    for f in rec.findings:
        by_scen[f.scenario].append(f)
    for name in scenarios:
        fs = by_scen.get(name, [])
        n_fail = sum(1 for f in fs if f.severity == "fail")
        n_warn = sum(1 for f in fs if f.severity == "warn")
        result = "❌ " + str(n_fail) if n_fail else ("⚠️ " + str(n_warn) if n_warn else "✅")
        start, end = rec.scenario_times.get(name, (0, 0))
        reqs = sum(1 for r in rec.requests if r.scenario == name)
        notes = "<br>".join(rec.notes.get(name, []))
        lines.append(f"| {name} | {result} | {end - start:.0f}s | {reqs} | {notes} |")

    lines += ["", "## Findings", ""]
    if not rec.findings:
        lines.append("None.")
    grouped: Counter[tuple[str, str, str, str]] = Counter(
        (f.severity, f.scenario, f.check, f.message) for f in rec.findings
    )
    for (sev, scen, check, msg), n in sorted(
        grouped.items(), key=lambda x: (x[0][0] != "fail", x[0][1])
    ):
        times = f" (×{n})" if n > 1 else ""
        lines.append(f"- {ICON[sev]} **{scen}** `{check}`: {msg}{times}")

    lines += [
        "",
        "## Judge: intended vs decided",
        "",
        "What each answer was meant to be, and what the model or catalogue decided "
        "(before any host review).",
        "",
        "| Scenario | Challenge | Answer | Intended | Judge | Result | Reason |",
        "|---|---|---|---|---|---|---|",
    ]
    agree = disagree = 0
    for v in rec.verdicts:
        if v.intended in ("correct", "incorrect", "retake"):
            got = "retake" if v.result == "retake" else v.verdict
            if v.decided_by in ("exact", "auto") or got is None:
                continue
            ok = got == v.intended
            agree += ok
            disagree += not ok
            mark = "" if ok else " ❗"
        else:
            mark = ""
        answer = v.answer.replace("|", "/")[:60]
        reason = (v.reason or "").replace("|", "/").replace("\n", " ")[:120]
        lines.append(
            f"| {v.scenario} | {v.challenge_id} | {answer} | {v.intended} | "
            f"{v.verdict or '-'}{mark} | {v.result} | {reason} |"
        )
    lines += [
        "",
        f"Judge agreed with the intent {agree} times, disagreed {disagree} times "
        "(❗; only answers with a clear intent count).",
        "",
    ]

    lines += [
        "## Latency",
        "",
        "| Route | Method | n | p50 ms | p95 ms | max ms | errors | 4xx | 5xx |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    routes = defaultdict(list)
    for r in rec.requests:
        routes[(r.route, r.method)].append(r)
    for (route, method), rs in sorted(routes.items(), key=lambda x: -len(x[1])):
        ms = [r.ms for r in rs if r.status is not None]
        errors = sum(1 for r in rs if r.status is None)
        c4 = sum(1 for r in rs if r.status and 400 <= r.status < 500)
        c5 = sum(1 for r in rs if r.status and r.status >= 500)
        lines.append(
            f"| `{route}` | {method} | {len(rs)} | {_pct(ms, 0.5):.0f} | {_pct(ms, 0.95):.0f} "
            f"| {max(ms, default=0):.0f} | {errors} | {c4} | {c5} |"
        )
    lines += [
        "",
        "Latency includes the simulated network (wifi ≈ 30 ms round trip, weak ≈ 1.2 s).",
        "",
    ]

    lines += [
        "## Live updates",
        "",
        "| Scenario | mutations | samples | missed | p50 ms | p95 ms | max ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for line in (path.parent / "events.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["kind"] == "live_latency":
            lines.append(
                f"| {row['scenario']} | {row['mutations']} | {row['samples']} | {row['missed']} "
                f"| {row['p50_ms']} | {row['p95_ms']} | {row['max_ms']} |"
            )
    reconnects = list(rec.live_connects.values())
    if reconnects:
        lines += [
            "",
            f"Live connections per phone: median {statistics.median(reconnects):.0f}, "
            f"max {max(reconnects)} (1 = never dropped).",
            "",
        ]

    lines += ["", "## Final scores", ""]
    for line in (path.parent / "events.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["kind"] == "final_scores":
            lines.append(f"- **{row['scenario']}**: board {row['board']}; rules {row['oracle']}")
    text = "\n".join(lines) + "\n"
    path.write_text(text)
    return text
