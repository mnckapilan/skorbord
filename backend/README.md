# skorbord backend

FastAPI + SQLite (stdlib) + SSE. Game content lives in `src/skorbord/game.py`.

## Commands (run from `backend/`)

```sh
uv sync                                          # install deps (Python 3.13)
uv run uvicorn skorbord.app:app --reload         # dev server on :8000
uv run pytest -q                                 # tests (+ coverage)
uv run ruff check . && uv run ruff format --check .
uv run mypy                                      # strict, src + tests
```

OpenAPI schema: `GET /openapi.json`. Run a single uvicorn worker (SSE broker is in-memory).
After changing any API model, run `make api-types` from the repo root so the frontend types
stay in sync (CI checks this).

Schema changes: append a new SQL string to `MIGRATIONS` in `db.py`. Never edit an existing
one, because production databases have already applied it.

## Environment variables

| Var          | Default          | Notes                                              |
| ------------ | ---------------- | -------------------------------------------------- |
| `DATA_DIR`   | `./data`         | SQLite DB + photos (prod: Railway volume `/data`)  |
| `STATIC_DIR` | `../web/dist`    | Built frontend, served with SPA fallback if present |
| `ADMIN_KEY`  | `dev-admin-key`  | Logs a warning when left at the default            |
| `OPENROUTER_API_KEY` | none     | LLM judge; without it non-exact answers go to the host |
| `JUDGE_MODEL` | `deepseek/deepseek-v4.1-flash-1017` | OpenRouter model                    |
| `JUDGE_TIMEOUT_SECONDS` | `15`  | Per judge call (one retry on network/5xx errors)   |

`make dev-api` (repo root) loads these from the git-ignored `.env`. Tests never read it: they use
a fake judge, and the OpenRouter client is tested with `httpx.MockTransport`.

## API

All under `/api`. Players authenticate with `Authorization: Bearer <player token>`, the host with
`X-Admin-Token: <game admin token or ADMIN_KEY>`. Full schema: `/openapi.json`.

Public / players:
- `GET /health`, `GET /events` (SSE: `hello`, then `changed`)
- `POST /games` (create; returns the admin token once), `GET /games/{id}` (rounds, teams, clock)
- `GET /join/{invite_code}`, `POST /join/{invite_code}` (returns a player token)
- `GET /me`, `GET /me/submissions` (your team's answers and results)
- `POST /submissions` (one answer per team per challenge, while its round is playing)
- `GET /games/{id}/leaderboard` (totals, and which teams answered each challenge; no answer text)

Host (`/games/{id}/…`):
- `GET /admin`; teams: `POST /teams`, `PATCH|DELETE /teams/{team_id}`,
  `POST /teams/{team_id}/rotate-invite`; `DELETE /players/{player_id}`
- Clock: `POST /rounds/next`, `POST /rounds/end`, `POST /rounds/extend`
- Judging: `GET /judging`, `POST /submissions/{submission_id}/review`
  (`approved` / `rejected` / `clear`)

Public responses never include answers, `criteria`, invite codes or tokens; tests enforce it.
