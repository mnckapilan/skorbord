# Skorbord

A mobile-only web app for running a team scavenger-hunt game: anyone can create a game and
host it, players join with a short game code and form their own teams, answer each round's challenges in any
order before the timer runs out, answers are judged mostly automatically (exact match, else an
LLM), and everyone follows a live leaderboard.

Progress and what's next: [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Architecture

```
phones ──HTTPS + SSE──▶ FastAPI (one process) ──▶ /data volume
                         ├─ /api/*   JSON API + SSE live updates   ├─ skorbord.db (SQLite)
                         └─ /*       built React PWA (web/dist)    └─ photos/
```

- **Game content is code**: `backend/src/skorbord/game.py`, validated by Pydantic at startup.
  Games, teams and everything that happens during a game live in the database, referencing
  challenge IDs.
- **Judging**: text answers that aren't an exact match are judged in the background by an LLM
  via OpenRouter (`backend/src/skorbord/judge.py`); the host can overrule any verdict.
- **Scores are derived** from content + submissions on every request, never stored.
- **Live updates**: the server broadcasts a "changed" ping over SSE; clients refetch.
- **One process, one disk**: single uvicorn worker (the SSE broker is in-memory) and a single
  Railway volume.

| Part | Stack |
|---|---|
| `backend/` | Python 3.13, FastAPI, SQLite, sse-starlette, uv, ruff, mypy (strict), pytest |
| `web/` | Vite, React, TypeScript, Tailwind v4, shadcn + neobrutalism.dev, TanStack Query, vite-plugin-pwa, ESLint, Prettier, Vitest |

## Getting started

Prerequisites: [uv](https://docs.astral.sh/uv/), Node ≥ 22, pnpm.

```sh
make install
cp .env.example .env   # then set OPENROUTER_API_KEY (optional: without it the host judges)
make dev-api    # terminal 1: API on :8000
make dev-web    # terminal 2: app on :5173, proxies /api to :8000
```

To test on a phone on the same Wi-Fi, run `make dev-web HOST=0.0.0.0` and open the printed
Network URL. Ports can be changed with `API_PORT=` / `WEB_PORT=`.

### With Paseo

`paseo.json` defines everything Paseo needs to run agents on this repo in parallel worktrees:

- **Worktree setup** copies `.env` from the main checkout (if present) and runs `make install`. Each worktree gets its own `.venv`, `node_modules` and
  `backend/data/`, so test data never collides.
- **Services** `api` and `web` get their own ports per worktree. `web` proxies to its worktree's
  `api` automatically.
- **Commands** `check`, `test`, `fix`, `api-types` and `reset-data` can be started from any
  agent.
- Branch names, commit messages and PR descriptions follow the repo conventions.

Agent instructions live in [`CLAUDE.md`](CLAUDE.md). `AGENTS.md` is a symlink to it for other
agents.

## Everyday commands

```sh
make check            # everything CI runs: lint, types, tests, API contract
make fix              # auto-fix lint and formatting
make test             # unit tests only
make reset-data       # wipe the local dev database and photos
make api-types        # regenerate web/src/lib/api-types.ts after changing API models
make docker           # build + run the production image locally
```

See `backend/README.md` and `web/README.md` for per-project details.

## Editing the game

Edit `backend/src/skorbord/game.py`, then run `make test`. The schema tests fail on
duplicate IDs, bad values, etc. Keep round and challenge IDs stable once a game has started:
submissions reference them. The docstring at the top of `game.py` explains every field
(challenge types, `kind`, `judge`, `criteria`, points).

## CI

`.github/workflows/ci.yml` runs on every push and PR:

1. **backend**: ruff lint + format check, mypy, pytest
2. **web**: ESLint, Prettier check, `tsc`, Vitest, production build
3. **api-contract**: regenerates TS types from the FastAPI schema and fails if they differ
4. **docker**: builds the image and smoke-tests `/api/health` and the SPA
5. **deploy** (pushes to `main` only): `railway up` to production

## Deploying to Railway

Infrastructure is defined in `.railway/railway.ts`: one service built from the
`Dockerfile`, one replica, a health check on `/api/health`, and a 1 GB volume at `/data`.

- **Live URL**: https://skorbord-production-384aa4de.up.railway.app
- **Code deploys**: the `deploy` job in `.github/workflows/ci.yml` runs `railway up` on every
  push to `main`, after all checks pass. It uses a Railway project token (`RAILWAY_TOKEN`)
  stored on the GitHub `production` environment, which only `main` can use. Railway has
  no access to the GitHub repo. Manual deploy: `railway up --service skorbord`.
- **Infrastructure changes**: edit `.railway/railway.ts`, then `railway config plan` and
  `railway config apply`. Read the plan: apply deletes anything missing from the file,
  including the volume.
- **Admin key**: `ADMIN_KEY` is set directly on Railway and stored in your macOS Keychain
  (`security find-generic-password -s skorbord-admin-key -w`). Rotate it with
  `railway variables --set ADMIN_KEY=...`.
- **OpenRouter key**: `OPENROUTER_API_KEY` is a Railway variable (`preserve()` in IaC); locally
  it lives in `.env`. Rotate it in OpenRouter, then `railway variables --set` and update `.env`.
- **Reset after a rehearsal**: delete `/data/skorbord.db*` and `/data/photos/*`
  (`railway ssh`), then redeploy.

| Env var | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `/data` in Docker, `./data` locally | SQLite DB and photos |
| `STATIC_DIR` | `/app/web/dist` in Docker | Built frontend |
| `ADMIN_KEY` | `dev-admin-key` (logs a warning) | Admin access for every game |
| `OPENROUTER_API_KEY` | none | LLM answer judge; without it non-exact answers go to the host |
| `JUDGE_MODEL` | `deepseek/deepseek-v4.1-flash-1017` | OpenRouter model for judging |
| `JUDGE_TIMEOUT_SECONDS` | `15` | After this the answer goes to the host |
| `PORT` | `8000` | Set by Railway |

## Disclaimer

Skorbord is an independent hobby project. It is not affiliated with, endorsed by, sponsored by
or otherwise connected to IKEA, Inter IKEA Systems B.V. or the Ingka Group. IKEA, product names
such as BILLY or KIVIK, and IKEA's colours are trademarks of their respective owners and are
used here only to describe the game, which is played in an IKEA store. The IKEA catalogue tool
(`scripts/ikea`) reads IKEA's public, unofficial web endpoints; they can change without notice,
and you are responsible for using them in line with IKEA's terms. Product data and prices may
be out of date or wrong.

## License

[MIT](LICENSE)
