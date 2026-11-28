"""`skorbord-sim run|cleanup|list`: see sim/README.md."""

import argparse
import asyncio
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import httpx

from skorbord_sim import report
from skorbord_sim.game import Ledger
from skorbord_sim.record import Recorder
from skorbord_sim.scenarios import DEFAULT, SCENARIOS, Ctx

SIM_DIR = Path(__file__).resolve().parents[2]
PROD = "https://skorbord-production-384aa4de.up.railway.app"
TARGETS = {"prod": PROD, "local": f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}"}


def _base_url(target: str) -> str:
    return TARGETS.get(target, target).rstrip("/")


async def _run(args: argparse.Namespace) -> int:
    base = _base_url(args.target)
    names = DEFAULT if args.scenario == ["all"] else args.scenario
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print(f"unknown scenarios: {unknown}; pick from {list(SCENARIOS)}", file=sys.stderr)
        return 2
    async with httpx.AsyncClient() as c:
        health = await c.get(f"{base}/api/health", timeout=15)
        health.raise_for_status()
    out = Path(args.out) / datetime.now().strftime("%Y%m%d-%H%M%S")
    rec = Recorder(out)
    rec.event("run", target=base, scenarios=names)
    ctx = Ctx(
        base,
        rec,
        Ledger(SIM_DIR / ".ledger.jsonl"),
        args.keep,
        args.witnesses,
        out / "screens",
        args.seed,
    )
    print(f"Simulating against {base}; log in {out}")
    for name in names:
        start = time.monotonic()
        print(f"  {name} ...", end="", flush=True)
        with rec.in_scenario(name):
            try:
                await asyncio.wait_for(SCENARIOS[name](ctx), timeout=args.timeout)
            except Exception as e:
                rec.finding(
                    "scenario-ran",
                    "fail",
                    f"crashed: {type(e).__name__}: {e}"[:400],
                    traceback=traceback.format_exc()[-2000:],
                )
        fails = sum(1 for f in rec.findings if f.scenario == name and f.severity == "fail")
        print(f" {time.monotonic() - start:.0f}s, {fails} failures")
    text = report.write(rec, base, names, out / "report.md")
    rec.close()
    print(f"\nReport: {out / 'report.md'}\n")
    print(text.split("## Judge")[0])
    return 1 if any(f.severity == "fail" for f in rec.findings) else 0


async def _cleanup(args: argparse.Namespace) -> int:
    base = _base_url(args.target)
    ledger = Ledger(SIM_DIR / ".ledger.jsonl")
    games = ledger.open_games(base)
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:
        for g in games:
            r = await c.delete(
                f"/api/games/{g['game_id']}", headers={"X-Admin-Token": g["admin_token"]}
            )
            ok = r.status_code in (204, 404)
            if ok:
                ledger.deleted(base, g["game_id"])
            print(f"{g['game_id']} {g['title']}: {r.status_code}")
    print(f"{len(games)} sim games on {base} cleaned up")
    return 0


def main() -> None:
    p = argparse.ArgumentParser(prog="skorbord-sim")
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run scenarios against a server")
    run.add_argument("--target", default="local", help="prod, local or a base URL")
    run.add_argument(
        "--scenario",
        nargs="+",
        default=["all"],
        help=f"scenarios (default: all but the slow ones): {', '.join(SCENARIOS)}",
    )
    run.add_argument(
        "--witnesses",
        type=int,
        default=0,
        help="real browser phones per game in the happy and bad-network scenarios",
    )
    run.add_argument("--keep", action="store_true", help="don't delete the games afterwards")
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--timeout", type=float, default=1200, help="per scenario, seconds")
    run.add_argument("--out", default=str(SIM_DIR / "reports"))
    clean = sub.add_parser("cleanup", help="delete every sim game the ledger still has open")
    clean.add_argument("--target", default="local")
    sub.add_parser("list", help="list scenarios")
    args = p.parse_args()
    if args.cmd == "list":
        for name, fn in SCENARIOS.items():
            print(f"{name:18} {(fn.__doc__ or '').strip().splitlines()[0]}")
        return
    sys.exit(asyncio.run(_run(args) if args.cmd == "run" else _cleanup(args)))
