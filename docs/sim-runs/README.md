# Simulator runs

Kept runs of the game simulator (`make sim`, see `sim/README.md`): `report.md` is the
summary, `events.jsonl.gz` every request, answer, live ping and finding
(`gzip -dc events.jsonl.gz | jq -c 'select(.kind == "finding")'`), `screens/` what the browser
phones showed.

| Run | Target | Notes |
|---|---|---|
| [2026-11-28-prod](2026-11-28-prod/report.md) | production | First full run. Found: lost join replies strand players, duplicate answers from retries, hedged answers pass catalogue checks, teammates colliding while an answer is checked. |
