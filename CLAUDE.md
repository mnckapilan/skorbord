# Skorbord: agent guide

Mobile-only web app for a one-off team game (12 players, 3 teams of 4, about 90 minutes, played
in a store). Players join on their phones, submit answers and photos, answers are judged mostly
automatically (exact match, else an LLM via OpenRouter, with the host as fallback), and everyone
follows a live leaderboard. Live at https://skorbord-production-384aa4de.up.railway.app.
Progress and what's next: `docs/ROADMAP.md` (update it when a milestone lands).

## Architecture rules (don't break these)

1. **Game content is code; games are data.** Rounds, challenges and answers live in
   `backend/src/skorbord/game.py` (`CONTENT`), validated by the Pydantic models in `schema.py` at
   startup, and are shared by every game. Anyone can create a game at runtime (DB `games` table);
   its join code, teams and players live in the DB. The DB never stores content, only stable
   string IDs. Never rename a round or challenge ID once a game has started.
2. **The DB stores only what happens during the game:** games, teams, players, submissions,
   judgements (a verdict, stored once: the LLM's, or a check against the IKEA catalogue, with
   the item and price it matched), per-game key/value `game_state` (e.g. round start/end
   times; the round phase is derived, never stored).
   Schema changes are **new** entries appended to the migrations list in `db.py` (uses
   `PRAGMA user_version`). Never edit an existing migration.
3. **Everything else is derived.** Scores, leaderboard, progress and recap are computed from
   content + DB on each request. Never store a score.
4. **The server is the only authority** on time (deadlines, who was first), scoring and what each
   viewer may see. Answers, the game's join code, admin tokens and player tokens must never reach
   public endpoints (the join code is only in the host's view and a player's own `/api/me`): `Content.public()` strips answers and tests prove it. Keep it that way for every new endpoint.
   The one exception is the results (`GET /api/games/{id}/recap`, `views.recap`): once a round
   is over it reveals that round's answers, solutions, hints and every team's entries; a round
   still running or not started is never in it.
5. **Live updates = ping + refetch.** Mutations call `broker.publish()`. Clients get an SSE
   `changed` event and TanStack Query refetches (`web/src/lib/live.ts`). Don't push data over SSE.
6. **No real logins, self-organised teams.** The game's join code (6 characters that can't be
   misread, `/join/<code>`, any case) plus a name gives a random player token kept on the phone
   (`Authorization: Bearer`). Players then start or pick a team (`POST`/`PUT /api/me/team`):
   free outside rounds; during one only a player with no team may pick one, so points stay with
   the team that earned them. The host can move anyone at any time. A team left empty that
   never played is deleted. "My team" on the phone comes from the live game view, not storage. Creating a game returns a per-game
   admin token (`X-Admin-Token`); `ADMIN_KEY` is also accepted as admin for any game (recovery).
7. **One process, one disk.** Single uvicorn worker (the SSE broker is in-memory), SQLite plus
   photos on one Railway volume at `/data`. Never add replicas or workers.
8. **The IKEA catalogue is a separate, read-only DB** (`/data/catalogue/ikea.db`, `catalogue.py`),
   never tables in the game DB. It's reference data: built offline from a snapshot
   (`make ikea-snapshot catalogue`), uploaded with `make catalogue-upload` (needs `ADMIN_KEY`),
   swapped in one step, with its own format version instead of migrations. Content points at
   items by number (`ItemFact`, `ItemChallenge`, `PriceHuntChallenge`); judging consults the
   catalogue when an answer arrives and stores the verdict, so a new snapshot never changes a
   decided answer. Catalogue lookups are host-only; never on public endpoints (the results may
   name the item behind a revealed answer, nothing more).

## Layout

```
backend/src/skorbord/   app.py (factory + lifespan), api.py (/api routes), models.py (API models),
                        schema.py (content models), game.py (content), db.py (sqlite +
                        migrations), repo.py (SQL), views.py (row -> model), clock.py (round
                        clock), photos.py (photo files), scoring.py (results + points),
                        judge.py (OpenRouter LLM judge + prompts, incl. price tags),
                        judging.py (catalogue checks + background judging), guard.py
                        (judge budget + input filters), catalogue.py
                        (IKEA catalogue DB), storage.py (per-game caps, free-space
                        guard, cleanup of idle games and stray photos), auth.py, deps.py,
                        events.py (SSE broker), limits.py (rate limits), settings.py (env)
backend/tests/          pytest; fixtures in conftest.py (tmp DATA_DIR, TestClient)
web/src/                routes/ (screens), components/ (app components), components/ui/
                        (vendored shadcn + neobrutalism), lib/ (api, live updates, queries)
web/e2e/                Playwright browser tests; fixtures.ts (server per worker, game, phones)
scripts/ikea/           IKEA catalogue snapshot tool (+ README with jq recipes)
sim/                    game simulator: bots + browser phones play whole games against a
                        server and report (own uv project, imports the backend; README)
.railway/railway.ts     Railway infrastructure as code
.github/workflows/ci.yml  CI + deploy
```

## Commands

Run everything through `make` from the repo root (`make help` lists them all):

- `make install`: uv sync + pnpm install
- `make dev-api` / `make dev-web`: dev servers. Ports via `API_PORT` / `WEB_PORT`. Vite proxies
  `/api` and `/photos` to `API_PORT`. `make dev-api` loads the git-ignored `.env` (copy
  `.env.example`) for local secrets such as `OPENROUTER_API_KEY`.
- `make check`: **run before saying you're done.** Lint, format, types, tests, API contract
  (same as CI).
- `make e2e`: browser tests (Playwright). **Also run it before you're done if you touched the
  UI, live updates or anything a player does.** CI runs it too. Pass Playwright flags with
  `ARGS`, e.g. `make e2e ARGS="-g offline --headed"`. One-off setup: `make e2e-install`.
- `make sim TARGET=local|prod`: the game simulator (`sim/README.md`): scenarios with up to 20
  phones on bad connections, races, host chaos and bad input, checked against the rules; report
  in `sim/reports/`. It plays against production with the real judge and deletes its `[sim]`
  games afterwards (`make sim-cleanup TARGET=prod` after a crash). Never while a real game is on.
- `make fix`: auto-fix lint and formatting
- `make api-types`: regenerate `web/src/lib/api-types.ts` after changing any API/Pydantic model
  (CI fails if it's stale). Never hand-edit that file.
- `make reset-data`: wipe the local dev DB and photos
- `make prod-wipe`: wipe **production's** games, players, answers and photos for a fresh start
  (lists them, asks you to type `wipe`; keeps the IKEA catalogue). Needs a `railway link`ed
  checkout or `RAILWAY_PROJECT`. Never while a real game is on.
- `make ikea-snapshot` / `make catalogue` / `make catalogue-upload CATALOGUE_URL=...`: pull IKEA
  data, build `ikea.db`, upload it (see `scripts/ikea/README.md`)

Paseo users: `paseo.json` defines `api` and `web` services with per-worktree ports.

## Conventions

**Backend (Python 3.13, uv):**
- Use `uv` only, never pip.
- Ruff with line length 100. mypy strict over `src` and tests.
- Pydantic models are frozen.
- Every endpoint gets a typed `response_model`, because the frontend types are generated from
  OpenAPI.
- Tests use the `client` fixture. Coverage is 100%; keep it there.
- Tests never touch the network: the app gets a `FakeJudge` (`tests/helpers.py`); test the
  OpenRouter client with `httpx.MockTransport`.
- pytest turns warnings into errors.

**Frontend (pnpm, React 19, TypeScript strict):**
- Server data goes through TanStack Query: define `queryOptions` in `lib/queries.ts` (e.g.
  `gameQuery`) on top of the typed helpers in `lib/api.ts`. No ad-hoc `fetch` in components.
- Tests use Vitest + Testing Library. Mock `fetch`/`EventSource` (see `src/test/`).
- Player sends (answers, photos, hints) show their state with `SendStatus`: waiting while
  offline, a plain message on failure (`sendError`), a warning near the deadline. Requests
  time out (`NET` in `lib/api.ts`) and fail with `NetworkError`, never the browser's raw error.
- Browser tests (`web/e2e/*.spec.ts`) cover what unit tests can't: real browsers, the real
  server, SSE, the service worker, the network going away. They run against a production
  build served by uvicorn (like Railway), on a phone viewport in Chromium (Android) and WebKit
  (iPhone). Each worker has its own server and temp data dir; seed through the API (`game`
  fixture), drive phones with `newPhone()`, use `context.setOffline()` for the network and
  `server.stop()`/`start()` for a deploy. A test fails if the server logs a traceback.
  Never call the real LLM: the server runs without `OPENROUTER_API_KEY`.
  Fake a bad network with `page.route` (abort, or never answer) plus `page.clock` to jump past
  timeouts. On WebKit, `page.route` can't see requests that go through the service worker,
  so such specs set `test.use({ serviceWorkers: 'block' })`.

**Mobile-only UI (neobrutalism, IKEA colours):**
- Tap targets at least 56px (`Button` default is `h-14`).
- Real sends (an answer, a photo, the host's clock) go in the bottom `StickyBar`, one per
  screen. Navigation ("Open round", "See the results") stays in the page, never in the bar.
- The `TabBar` shows only on top-level screens (Play, Team, Board, Admin). Screens with a back
  button (round, challenge, results, gallery) hide it; the top bar carries your team's score.
- Colours: `brand` (IKEA blue) for chrome, `main` (yellow) for actions and your team,
  `urgent` (red) for the last minute. Team colours (`PALETTE` in `api.py`) avoid blue and yellow.
- Motion: `motion/react` with `m.*` components (`LazyMotion` strict, in `MotionRoot`). Big
  moments only (verdicts, score changes, round start/end, podium), never blocking a tap, and
  `reducedMotion="user"`. Moments fire on changes seen live, not on page load (`useChange`).
- No hover-only states.
- Inputs at least 16px (stops iOS zoom); `inputMode="decimal"` for prices.
- Respect `env(safe-area-inset-bottom)`.
- Add components with `pnpm dlx shadcn@latest add https://neobrutalism.dev/r/<name>.json`, then
  re-apply our tweaks (3px borders, `:active` press effect, larger sizes).
- There is no Sonner. Use the neobrutalism `toast`.

**Commits:** Conventional Commits with a scope (`backend`, `web`, `infra`, `ci`, `game`).

## Gotchas

- **One SQLite connection, one thread.** The app shares a single connection, so everything
  that touches it must run on the event loop: endpoints and dependencies that take `Db` are
  `async def`. A sync `def` runs in FastAPI's thread pool and corrupts results under load
  (rows from another query, "Game not found"). `tests/test_db_threading.py` enforces it.
- **TypeScript is pinned to 6.x.** typescript-eslint and openapi-typescript break on TS 7, and
  Dependabot is told to skip that major version.
- **PWA:** the service worker precaches the app shell only. Never runtime-cache `/api` or
  `/photos`. It's off in dev, so test installs against a production build.
- **Photos:** resized on the phone before upload (1600px long edge, JPEG quality 0.7,
  `lib/photo.ts`), sent as multipart to `POST /api/submissions/photo`, stored flat under
  `DATA_DIR/photos` with random names (`photos.py`) and served at `/photos/<name>`. The URL is
  the capability: only your own team's submissions, the host's judging log, and the post-game
  gallery and results (photos only once the game is `finished`) may return one. Never put a
  `photo_url` in a public model.
- **Resends:** every player send (join, answer, photo) carries a `request_id` from
  `useRequestIds` (`web/src/lib/requestId.ts`), reused when the same thing is sent again; the
  server returns what it stored for that id. New player mutations that create rows need the
  same.
- **Vite 8** allows one dev server per checkout. Use a separate worktree for a parallel stack.
- **npm 12** blocks install scripts. The Railway CLI needs
  `npm i -g @railway/cli --allow-scripts=@railway/cli`.

## Deploy and infrastructure

- **Deploys:** every push to `main` that passes CI deploys automatically (the `deploy` job runs
  `railway up` with the `RAILWAY_TOKEN` on the GitHub `production` environment). Don't push to
  `main` unless asked. Use branches and PRs.
- **Infrastructure changes:** edit `.railway/railway.ts`, run `railway config plan`, and get the
  user's OK before `railway config apply`.
  - Apply **deletes anything missing from the file, including the volume holding the game
    data.**
  - Never apply a plan that destroys `skorbord-data`.
  - The service and volume both stay in `europe-west4-drams3a`. A region change moves the
    volume, which the plan marks as destructive.
- **Secrets:** `ADMIN_KEY` and `OPENROUTER_API_KEY` are Railway variables (`preserve()` in IaC,
  set with `railway variables --set`). `ADMIN_KEY` is also in the user's macOS Keychain
  (`skorbord-admin-key`); `OPENROUTER_API_KEY` lives in the local `.env`. Don't put new secrets
  in the Keychain. Never print, log or commit secrets.
