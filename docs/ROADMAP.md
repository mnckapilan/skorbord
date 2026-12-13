# Skorbord roadmap

Where the app stands, the game rules decided so far, and what comes next. Update this when a
milestone lands or a rule changes. Architecture rules and conventions live in `CLAUDE.md`; this
file is about product scope.

_Last updated: 2026-11-28. M1–M3 and judging slice 1 are merged and live; judging slices 2
(photo uploads + gallery) and 3 (photos judged by the LLM), real content, guesses, races, hints
and multi-photo answers are built; results (answers revealed after each round, end-of-game
recap) and host point adjustments are built; points are in tens and races rank by finishing
order; notifications (live feed + toasts) are built._

## How the game works today

- **Content is code.** `backend/src/skorbord/game.py` (`CONTENT`) defines the rounds and their
  challenges, shared by every game. The current content is a **placeholder** (sample "Store
  Showdown"); the real questions still need writing.
- **Games are created in the app.** Whoever creates a game is its host (per-game admin link,
  `/g/<id>/admin#token=…`). The host shares the game's code (or its link, `/join/<code>`);
  players join with a name, then start a team or join one. They can switch until a round
  starts and again in the breaks; the host can move anyone at any time.
- **Rounds run on a timer.** The host starts each round. All of a round's challenges open at once
  and teams answer them **in any order** until the countdown ends (or the host ends it early or
  adds 5 minutes). Between rounds there's a break; after the last round the game is over.
- **Answers are judged mostly automatically.** Exact matches instantly, everything else by an
  LLM; the host only steps in when the model is unsure or to overrule it.
- **Scores are derived**, never stored.

## Game rules decided so far

| Rule | Decision |
|---|---|
| Answers per challenge | One per team (any teammate). It can be changed while the round runs; the latest counts and every attempt is kept. `locks`: "never" (default: questions, guesses, hunts), "when_correct" (default: finds, i.e. `item` and `first_correct`; races go by when it first counted) or "on_submit" (one try). A find or one-try answer can't be changed while it's being checked (its lock depends on the verdict; the message names the teammate who sent it); a question can |
| When teams see results | `reveal`: "end" (default for quiz and guess, so changeable answers can't be brute-forced: "Saved" until the round ends, and the board leaves them out) or "now" (default for the rest). The host sees verdicts at once |
| Player wording | Valid (hunt entry that counts, ranked) vs Correct (the right answer); Saved (result at the end); Changeable / Locked / Final; chips on each challenge: Changeable / Locks when correct / One try, Checked at once / Result at the end |
| When | Only while that challenge's round is playing (server time) |
| Order | Any order within a round; challenge numbers = place in the round (stable) |
| Points | In tens: `points` or 10 by default (harder challenges 20–50); doubled in a `double_points` round; only "correct" scores. Hints cost `hint_cost` (default 10) |
| Guesses | Closest wins by `places` (default 30 / 10, ties share); teams further back get nothing |
| Text answers | Exact normalized match → correct instantly; otherwise the LLM decides |
| Judging priority | Host decision > exact match > model verdict |
| Unsure / judge error / no API key | Goes to the host ("Host check" for players) |
| Judge guards | Answers that look like instructions to the model, or are over 100 characters, photos over 2 MB, and anything past the judge budget (per game, and per hour across games) skip the model and go to the host. The same answer again from the same team reuses its earlier model verdict |
| Photos | `judge: "llm"` (default for `first_correct`): the vision model decides, unsure → host. `"none"` (default for `best_by_deadline`): counts on upload. `"host"`: waits for the host. The host can always overrule |
| IKEA catalogue answers | Checked against the loaded snapshot when the answer arrives; the verdict (and the item/price it matched) is stored once, so a new snapshot never changes it. No catalogue or unknown item → host |
| Quiz facts (`ItemFact`) | Catalogue match → correct at once; otherwise the LLM judges with the catalogue's value as the expected answer and the item's record as context |
| Item numbers (`item`) | Checked against `ItemCheck` by the catalogue, no model |
| Price hunts | Photo of a price tag; the model reads it (re-reads with matching catalogue items as context if the number isn't found); the **catalogue price counts**, a tag that disagrees → host; a tag the model can't read (blurry, glare, cut off) → the team is asked to **retake** it (scores 0 until then; the host can still decide). Best team gets `points` (default 50), others `points` × best ÷ theirs, rounded, at least 1; ties share. Live on the board; teams may send a better tag any time, latest counts |
| Races (`first_correct`, `item` with `points_split`) | Points by finishing order: `points_split` (default 30 / 20 / 10). The earliest *submission* (server time) that ends up correct gets the first, the next the second, and so on; every team after that gets the last; ties share the better place. One place (e.g. `(10,)`) means no race: everyone scores the same. The challenge screen shows "1st 30 · 2nd 20 · then 10". Finishing order, not clock time: all challenges open at once, so a clock-based decay would punish a team for the store's layout and the order it chose |
| Visibility during the game | Players see their own team's answers and results; for other teams only *that* they got a challenge right (chips), never their answers, photos or the model's reasons |
| Visibility after a round | Once a round is over (time's up or ended), everyone sees its answers (`solution`, quiz/guess answers, catalogue facts), hints and every team's typed answers, finds and points. Photos only once the whole game is over |
| Host adjustments | The host gives or takes 5–500 points per entry (in steps of 5) with a reason; it counts at once, shows on the board (`+20 from the host`) and, with its reason, in the results. Can be undone |
| Upcoming rounds | Name and length visible, challenges hidden until the round starts |

## Done

### Self-organised teams and a new home page
- Home page: animated SKÖRBÖRD card with Join a game / Create a game. Games need a title.
- One short join code per game (no 0/O, 1/I/L...), typed on the home page or opened as a
  link; unknown codes are explained on the spot.
- Players start or pick their own team (Team tab), switch outside rounds, and see new teams
  appear live. The host sees who's not in a team yet and can move anyone. Per-team invite
  links are gone (migration 9 rebuilds `players` so a player can be teamless).

### M1: join with a link
- Create a game, add teams, copy each team's invite link, join with a name.
- Names are unique per game; links can be regenerated; the host can remove players.

### M2: host screen and round clock
- Host screen: teams with rosters (add, rename, recolour, delete), copy invite / admin links,
  start next round, end round early, +5 min.
- Live countdown on every phone, corrected for phone clock skew; the server decides all times.
- `ADMIN_KEY` works as admin for any game (recovery if the host loses their phone).

### M3: quiz answers, scoring and live progress
- **Play tab = rounds.** Big live-round card (countdown, your team's progress, every team's
  answered count); finished rounds can be reviewed; upcoming rounds hide their challenges.
- **Round screen.** Numbered challenges with a kind icon (text / number / photo), points on the
  right (or your result once answered), chips for other teams that got it right. Answered
  challenges sink to the bottom.
- **Challenge screen.** Answer input, your result, an "Other teams" list.
- **Board.** Ranked teams, shared ranks on ties, your team highlighted.
- Photo and number challenges are **visible stubs** (disabled "Take photo" / number input).

### Judging slice 1: text answers judged by an LLM
- Non-exact text answers are judged in the background via OpenRouter (`JUDGE_MODEL`, default
  `deepseek/deepseek-v4.1-flash-1017`, which also accepts images). Players see "Checking…" for
  1–3 s, then ✓/✗. Lenient on spelling and wording, strict on substance; hedged answers and
  prompt injection are wrong. Live-tested on 9 tricky answers: all judged correctly.
- Content: `QuizChallenge.judge` (`"llm"` default or `"exact"`) and optional private `criteria`.
- Verdicts are stored once in the `judgements` table (migration 3); startup re-judges anything
  left unjudged; a crashing judge records an `error` verdict (→ host) instead of hanging.
- Host screen **Judging** log: every text answer with a ✓/✗ badge, the model's verdict and
  reason, Approve / Reject / Clear. Items needing the host come first.
- Code: `judge.py` (OpenRouter client + system prompt), `judging.py` (background flow),
  `scoring.py` (`decide`).

### Judging slice 2: photo uploads + end-of-game gallery
- **Taking a photo.** Photo-kind `first_correct` / `best_by_deadline` challenges get a real
  flow (`PhotoAnswer`): `<input type="file" accept="image/*" capture="environment">`, resized
  on the phone (`lib/photo.ts`: 1600px long edge, JPEG 0.7, EXIF and GPS dropped), preview,
  Retake, upload with a progress bar (XHR, `uploadPhoto` in `lib/api.ts`), and "Try again"
  that keeps the same photo after a failure.
- **Upload.** `POST /api/submissions/photo` (multipart `challenge_id` + `photo`): same open /
  one-per-team checks as text, max 10 MB, JPEG/PNG/WebP by magic bytes. The request's arrival
  time counts, so an upload started before the deadline isn't lost to a slow connection.
- **Storage.** `DATA_DIR/photos/<random>.jpg`, served at `/photos/<name>` (registered before
  the SPA fallback, immutable cache headers, never cached by the service worker). Random names
  are the access control: only your team's submissions, the host's log and the gallery return
  a `photo_url`.
- **Judging.** Photo challenges have a private `judge`: `"none"` (counts on upload, "Counts on
  upload" in the log) or `"host"` (Host check until approved). The host Judging log shows the
  photo with Approve / Reject / Clear.
- **Retries.** A rejected photo can be replaced while the round runs ("Try another photo").
  Every attempt is stored; scoring, the board and "my submissions" use each team's latest
  attempt per challenge (`scoring.latest_only`).
- **Gallery.** `GET /api/games/{id}/gallery` returns 403 until the game is `finished`, then
  every photo taken, rejected ones too (`counted: false`, "Didn't count"), grouped by
  challenge. Optimised for fun: the near-misses are part of the show. Screen at `/g/<id>/gallery`, linked from the
  game-over banner.
- Still to do: **test on a real phone over store Wi-Fi / 4G** (uploads are the riskiest part).

### Judging slice 3: photos judged by the LLM
- Photo `judge` options are now `"llm"` (default for `first_correct`), `"none"` (default for
  `best_by_deadline`: creative photos) and `"host"`; optional private `criteria` like quiz.
- The photo goes to the same model (`JUDGE_MODEL`) as a base64 data URL with its own prompt
  (`PHOTO_SYSTEM_PROMPT` in `judge.py`): lenient on photo quality, strict on substance,
  screens/printouts don't count, text in the photo is untrusted. Same verdicts and fallbacks
  as text (unsure / error / no key → host); a photo the model rejects can be retried.
- The model reasons over photos, so they get `max_tokens` 1500 (at 200 it often ran out
  before answering) and their own timeout (`PHOTO_JUDGE_TIMEOUT_SECONDS`, default 45 s).
  Players see "Checking your photo…" for about 1–12 s.
- Live-tested on 7 photos (sharp and heavily blurred keyboards, an Amiga, a mouse, a mouse
  with an injection note written on it, a shelf for "keyboard" and for "red under €5"): all
  judged correctly.

### IKEA catalogue (Croydon) and catalogue-aware judging
- `make ikea-snapshot` pulls the whole IKEA GB catalogue (~19k items: price, size, colour,
  category, rating) plus Croydon's stock and self-serve aisle/bin, about 13 minutes, polite and
  resumable. `make catalogue` builds `ikea.db`; `make catalogue-upload` puts it on the volume
  (`ADMIN_KEY` only). See `scripts/ikea/README.md`.
- Content: `ItemFact` quiz answers, `item` challenges (`ItemCheck`), `price_hunt` photo
  challenges (`rank`, `check`, `judge` "llm"/"host"). Rules in the table above.
- Judging: catalogue verdicts are recorded synchronously at submit (`judging.judge_now`, model
  `catalogue:<snapshot date>`); judgements carry `item_no` and `price_gbp` (migration 4) and a
  `retake` flag for unreadable photos (migration 5, result `retake`). The tag reader is
  `Judge.read_tag` (`TAG_SYSTEM_PROMPT`).
- Host screen: judging log shows the catalogue item and the price that counts; catalogue
  section shows the loaded snapshot, items the content points at that it lacks, and an item
  lookup (number or name, accents optional).
- Fixed on the way: the gallery marked model-approved photos as "Didn't count".
- Still to do: **live-test tag reading** on real Croydon tags (cheap, 50p items, blurry shots).

### Real content, guesses, races, hints and multi-photo answers
- **Content:** a 10-minute warm-up that only checks phones work (players count, which store,
  IKEA logo photo, team selfie), then one 75-minute round with 15 real challenges, checked
  against the 2026-11-28 snapshot. The old placeholder lives on as `tests/sample_content.py`,
  which the tests use, so the real content can change freely.
- **`guess` is playable:** number input; closest wins by `places` (now default 30 / 10, ties share);
  `answer` a number or an `ItemFact` (target recorded once in `judgements.value`).
  `ItemField` gained `packages`.
- **Races scored:** `first_correct`, and `item` with `points_split`: earliest correct
  submission gets `points_split[0]`, others `[1]` (now ranked by finishing order; see the rules).
- **Tag photos for `item`:** `kind="photo"` reads the tag like a price hunt, then checks `ItemCheck`.
- **Savings hunt:** `PriceHuntChallenge(measure="saving")` ranks by catalogue previous price minus
  price; no previous price in the catalogue → host.
- **Several photos:** `photos=("Price tag", "...")` on photo challenges; the upload takes one
  `photo` part per label; the tag (photo 1) is read, then the model checks all photos with
  `criteria`. Extra photos live in `submission_photos` (migration 6).
- **Hints:** `hint` + `hint_cost` (now default 10), private until a team asks (`POST /api/hints`,
  `GET /api/me/hints`); costs the team points once, shown on the board.
- Still to do: **live-test** the multi-photo prompt and the KIVIK / Z / long-name tag reads in store.

### Live connection: reconnect and catch-up
- `lib/live.ts` owns the SSE connection: on any error it closes and retries with exponential
  backoff and full jitter (1s up to 30s). A watchdog drops a socket that goes quiet: no `hello`
  within 10s of connecting, or nothing for 40s once connected. The server sends a named `ping`
  every 15s so the client can see it; SSE comments never reach JavaScript.
- Catch-up is a full resync: every `hello` (each connect, the first one included) refetches all
  queries, so there's nothing to replay and no `Last-Event-ID`.
- Offline: no retries; reconnects as soon as `online` fires. In the background: closes, then
  reconnects and resyncs when the screen is visible again.
- Players see a strip under the top bar: "Reconnecting…" once a drop lasts over 3s (so deploys
  and blips don't flash), "You're offline" right away. Only in game screens.
- Still to do: **test on a real phone**: airplane mode, Wi-Fi ↔ 4G, locked screen, a deploy
  mid-game.

### Browser tests (Playwright)
- `make e2e`: a production build on uvicorn, in phone-sized Chromium and WebKit, run in CI
  (deploys wait for it). Covers joining, live updates from the host, a phone going offline and
  catching up, and a server restart mid-game.
- They found a real bug on the first day: two auth dependencies were sync, so FastAPI ran them
  in its thread pool against the shared SQLite connection, and concurrent requests returned
  wrong rows ("Game not found", 500s). Fixed (all DB access on the event loop) and guarded by
  `tests/test_db_threading.py`.

### Results and host adjustments
- **Results** (`/g/<id>/results`, `GET /api/games/{id}/recap`): every round that's over, in
  game order. Each challenge card shows the answer (yellow strip, with the catalogue item
  behind it) and who won a compared challenge; tap to open every team's entry: their answer,
  the item they found, how far a guess was off, a hunt's saving, points, who sent it,
  "Changed 2×", "Took the hint", and photos (full screen) once the game is over. "Show results
  for" picks a team to highlight (your own by default) and shows its result and round total
  on the closed cards. "Open all" / "Close all".
- **Game over:** a podium (2nd, 1st, 3rd, ties at the same height, crown on the winner), "How
  the points add up" (per round, hints, host, total), and awards worked out from the entries:
  fastest finders (races), sharpest guessers, bargain hunters, most valuable player, never gave
  up (most changed answers), hint lovers. Sticky "See all the photos" goes to the gallery.
- **During a break** the results show the answers so far and the breakdown; the Play banner
  links to them. A finished round's screen has "See the answers"; a finished challenge shows
  its answer and every team instead of the plain "Other teams" list.
- **Content:** optional private `solution` per challenge (shown as the answer; needed for
  finds and hunts, quiz and guess answers show without it). The real content has solutions for
  the palindrome, Z, cheapest lamp, biggest saving and cheapest Christmas item, checked against
  the 2026-11-28 snapshot.
- **Host adjustments** (`adjustments` table, migration 7; `POST/GET/DELETE
  /api/games/{id}/adjustments`): the Admin **Points** section picks a team, Give / Take, an
  amount (stepper, 1–50) and a reason; the list below undoes one. Totals stay derived.
- Still to do: re-check the content's `solution` texts against the game-morning snapshot.

### Sends on patchy Wi-Fi
- Every request gives up after 15s (`NET.requestTimeoutMs`); a photo upload after 30s with no
  progress and no response (`NET.uploadStallMs`), so a slow upload still finishes. Failures
  are a `NetworkError` (offline or timeout) instead of the browser's "Failed to fetch".
- Offline sends wait and go by themselves when the phone is back online: the button says
  "Waiting for connection…" with a note under it.
- A failed send says we can't tell whether it got through (the request may have arrived even
  if the response didn't), and to send again if it doesn't show up. Resending is safe: joins,
  answers and photos carry a `request_id` (`lib/requestId.ts`), reused when the same thing is
  sent again, and the server returns what it stored the first time (no ghost player, no "name
  taken", no duplicate answer).
- With 2 minutes or less left, a stuck send gets a warning that it only counts once it
  reaches the server, then "Time's up" at the deadline (`SendStatus`).
- Browser tests for each case in `e2e/sends.spec.ts`.

### Deleting games and the game simulator
- The host (or `ADMIN_KEY`) can delete a game for good: `DELETE /api/games/{id}` and a
  **Delete game** button at the bottom of the host screen. Rows and photo files go in one
  transaction; a verdict arriving for a deleted game is dropped.
- `sim/` (`make sim TARGET=prod`): bots and Playwright phones play whole games against a
  server: happy path, changing answers, races, host chaos, bad input, photo judging, 20 phones
  on bad connections, a reconnect storm, the deadline. Answers come from the content and the
  target's catalogue, photos are generated price tags. Checks scores against the rules, views
  against each other, leaks, live-update latency and convergence; reports the judge's verdicts
  against the intent. Games are deleted afterwards.

### Fixes from the first simulator run
- Lost replies: joins, answers and photos carry a `request_id` (migration 8); a resend returns
  the stored player or answer.
- Catalogue facts: a numeric fact only matches an answer with exactly its numbers and no
  hedging ("aisle 7 or 8", "maybe £55"); the model judges the rest, strictly on hedges.
- Teammates answering a question at once: all go through, the latest counts.
- Re-run against production: see `docs/sim-runs/`.

### Points in tens, races by finishing order
- Every default ×10 (plain 10, guesses 30 / 10, hunts 50, hints 10), so difficulty has room
  (20–50) and hunts rank smoothly. Host adjustments go up to 500, in steps of 5.
- Races give points by finishing order (`points_split`, default 30 / 20 / 10). The challenge
  screen lists the places; the results crown the first.
- `game.py` rebalanced: wild guesses and rare finds are worth more (Z names 50 / 30 / 20,
  KALLAX aisle 30), easy ones less (soft toy 20, MALM packages 20 / 10).

### Frontend overhaul: IKEA colours, less chrome, motion
- Bottom bars: tabs only on top-level screens; inside a round, challenge or the results the top
  bar has a back button and your team's rank and points (taps to the Board). Navigation links
  left the sticky bar; it holds only real sends.
- IKEA colours: blue top and tab bars, yellow actions, red last-minute timer, shelf-tag
  `PriceTag` for points, answers and hints. Team palette without blue or yellow.
- Motion (`motion`): verdict stamp + confetti + buzz on a correct answer, shake on a wrong one,
  Allen-key spinner while judging, Polaroid drop for sent photos, hint tag flip, board rows
  reorder with count-up points, "+N" and rank arrows, full-screen "GO!" / "Time's up"
  moments, podium rising 3rd → 2nd → 1st with confetti, team-colour welcome on joining.
- "First!" badge: the board's answers carry `first` for the team holding first place in a race
  (ties share it; never while results are hidden). Round cards show it on your card or on the
  other team's chip, the challenge screen stamps "First!" instead of "Correct!" and lists
  "✓ first" under Other teams.

### Notifications
- **Feed** (`GET /api/games/{id}/feed`, `views.feed`, public): what everyone may see happen,
  newest first, last 50. Built on each request from the board's scoring, with nothing stored:
  scores on challenges whose results show at once (`correct`), race places (`race`), the
  current place on hunts and reveal-now guesses (`ranked`), and host points with their reason
  (`host`). Results revealed at the end of a round never appear, not even once it's over (the
  results cover those); never an answer, photo, price or found item. An event keeps its id
  while it stands, so a better tag is news but a place shifting under it isn't.
- **Toasts** (`useGameToasts`, mounted in `GameLayout`): the live ping refetches the feed and
  the board; ids the phone hasn't seen become toasts ("Blue got #2 first", "You lead #8",
  "+20 pts from the host for Red"), more than 3 at once (back from the background) become one
  "N new updates", and a new sole leader gets "Red takes the lead". Nothing on first load.
- **Board** lists the latest 15 under the teams.
- Fixed on the way: a ping that landed while a screen was still loading was lost (TanStack
  Query joins a query's first fetch instead of restarting it), so a phone could sit on
  "Waiting for the host" until the next ping. `resync` in `lib/live.ts` fetches those again;
  the browser test caught it about 1 run in 10.
- Not done: Web Push to locked phones (iOS needs an installed PWA, plus keys and
  subscriptions), round-ending warnings, hints taken.

### Rate limits (#18)
- In-memory token buckets (`limits.py`), `429` with `Retry-After` and a plain `detail` the
  phones already show. Per IP before a player has a token: new games 20/hour, joins 300 per
  10 min, wrong join codes 20 per 10 min (then even the right code is refused, so codes can't
  be guessed). Per player token after that: answers, photos, hints and team changes 30/min.
  Per game: the host's changes 120/min. Live-update connections: 60 per IP, 1000 in total.
- The client IP is `X-Real-IP`, which Railway's edge sets (`CLIENT_IP_HEADER`). `ADMIN_KEY`
  is never limited; a game's own admin token is (anyone can create a game).
- `RATE_LIMITS=false` turns them off; backend tests do (test_limits.py turns them on). Browser
  tests run with them on and create games with `ADMIN_KEY`. `make sim` passes with them on.

### Storage limits and cleanup (#20)
- **Per-game caps** (`storage.py`, settings): 40 players, 12 teams (players and the host),
  2,000 answers and 300 MB of photos per game. Hitting one is a 409 with a plain message the
  phone already shows ("This game is full: it already has 40 players."). Resends of something
  already stored still get it back.
- **Free-space guard**: below `MIN_FREE_BYTES` (500 MB) free on the data volume, new games and
  photo uploads get a 507, so the game DB keeps room to write. Text answers and joins still go.
- **Retention**: a game nothing has happened in for `GAME_RETENTION_DAYS` (30; no join, team,
  answer, hint, host points or round start) is deleted with its photos, like
  `DELETE /api/games/{id}`. Runs at startup and every `CLEANUP_INTERVAL_SECONDS` (an hour).
- **Stray photos** (a file no answer points at, e.g. a request that failed after saving) go
  once they're an hour old.
- **Operator report**: `GET /api/storage` (ADMIN_KEY only): free/total space, DB and photo
  bytes, game count, and whether uploads are accepted. Cleanup logs free space each run.

### Guarding the LLM judge (#21)
- Anyone can create a game, and the server's OpenRouter key pays for every model call, so
  `guard.py` sits in front of the model. Whatever it stops goes to the host (`unsure`, with a
  reason, model `guard`), like running without a key.
- **Budget:** `JUDGE_CALLS_PER_GAME` (default 300) and `JUDGE_CALLS_PER_HOUR` across all games
  (default 600, rolling, in memory: one process). A normal game needs about 100. Every model
  call counts (a price tag can take two reads and a photo check), via `judging.Metered`; each
  judgement stores how many calls it took (`judgements.calls`, migration 10), so a game's
  count survives a restart. The hourly window restarts with the process.
- **Input filters:** `scoring.clean` (NFKC, control characters to spaces, zero-width and bidi
  characters dropped, whitespace collapsed) runs before exact matching and before the model;
  the stored answer stays as typed. `guard.screen` keeps answers that look like instructions
  ("ignore previous instructions", role markers, chat-template tokens, "you are now", code
  fences, JSON, "verdict:") or are over 100 characters away from the model. Patterns are
  narrow on purpose; real answers are covered by tests.
- **Reuse:** the same answer again (after `normalize`) from the same team for the same
  challenge reuses the earlier model verdict (correct/incorrect only, and not one the host
  overrode) without a call.
- **Photos:** over 2 MB never go to the model (phones send a few hundred KB); the upload cap
  is still 10 MB.

## Next

### Number answers: `best_by_deadline`
- `best_by_deadline` with a number: scored at the deadline; `rank` highest/lowest wins; with no
  `rank` the host picks (`winner` status). Only the warm-up selfie uses it today (a photo that
  counts on upload), so this matters only for new creative or measured challenges.

### Game-day hardening
- PWA install.
- Rehearsal: done by the simulator (`make sim TARGET=prod`); run it after each deploy that
  touches play, and fix what its report finds.
- Back up `/data` before the event.

## Also needed

- **Real content.** Write the actual rounds and challenges in `game.py` (4–8 per round fits
  90 minutes better than the current 2–4), with `kind`, `judge` and `criteria` per challenge.
  Use the IKEA snapshot to find facts and prefer `ItemFact` over hard-coded prices. Price
  hunts need a twist: Croydon has 200+ items at £1 or less, many at 50p ("cheapest lamp").
- **Refresh the catalogue on game morning** (`make ikea-snapshot ARGS=--stock-only catalogue
  catalogue-upload ...`) before the first round.
- **Team screen.** Still the M1 roster view; could show your team's answers per round.
- **Challenge screen consistency.** Round cards only show teams that got it right; the challenge
  screen's "Other teams" list shows every team's status (answered / right / wrong). Decide
  whether to match.

## Working notes for agents

- **Local secrets:** copy `.env.example` to `.env` (git-ignored) and set `OPENROUTER_API_KEY`.
  `make dev-api` loads it; tests never do (they use a fake judge and mocked HTTP). Without a
  key, non-exact answers go to the host. Production has the key as a Railway variable.
- **Try it by hand:** run the Paseo `api` and `web` services, then seed with curl against
  `<web proxy URL>/api`: `POST /games` → `POST /games/{id}/teams` (header `X-Admin-Token`) →
  `POST /join/{join_code}` (code from `GET /games/{id}/admin`) → `PUT /me/team` →
  `POST /games/{id}/rounds/next` →
  `POST /submissions` (`Authorization: Bearer <player token>`). Give the user the host link
  (`/g/{id}/admin#token=…`) and the join link.
- **Check UI at phone size:** Playwright with `devices['iPhone 13']`, setting
  `localStorage['skorbord.session']` to act as a player.
- **Judge prompts** live in `judge.py` (`SYSTEM_PROMPT` for text, `PHOTO_SYSTEM_PROMPT` for photos). When changing one, re-run a handful of
  live answers against OpenRouter before merging (costs fractions of a cent).
