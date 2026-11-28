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

## API

- `GET /api/health`
- `GET /api/game` (no team codes, no answers)
- `GET /api/events` (SSE: `hello`, then `changed`)
