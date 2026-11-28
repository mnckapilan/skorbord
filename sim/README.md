# Game simulator

Bots (and optionally real browser phones) play whole games against a running server, local or
production, and report how the game behaved: what failed, what the judge decided, how fast
things were, and how quickly phones heard about changes.

```sh
make sim-install                      # once: Chromium for the browser phones
make sim                              # every scenario against make dev-api (API_PORT)
make sim TARGET=prod                  # ...against production
make sim TARGET=prod ARGS="--scenario races host-chaos --witnesses 2"
make sim TARGET=prod ARGS="--keep"    # leave the games there to look at (host links in the log)
make sim-cleanup TARGET=prod          # delete anything a crashed run left behind
cd sim && uv run skorbord-sim list    # the scenarios
```

Every run writes `sim/reports/<time>/`: `report.md` (summary), `events.jsonl` (every request,
answer, live ping and finding), and `screens/` (browser phones' screenshots). The exit code is
1 if any check failed.

## How it plays

- **Content is the real game** (`skorbord.game.CONTENT`, imported from the backend). Right,
  wrong and borderline answers come from the content and from the **target's own catalogue**
  (read through the host's admin endpoints), so they follow whatever snapshot it has loaded.
- **Photos are generated** (`images.py`): price tags of real catalogue items in IKEA's tag
  layout, photographed (tilted, shaded, noisy JPEG), a blurry tag, the IKEA logo on a sign, and
  drawings of people. The vision model rightly refuses the drawings ("not a real teammate"),
  so two-photo hunts land with the host, which the host bot then decides.
- **Phones** join with the game code and pick their team, keep a live connection to `/api/events`, refetch
  the game, board and their answers on every ping (one refetch at a time, like TanStack Query),
  and send answers with the app's timeouts (15 s, 30 s for photos). When nothing comes back
  they wait for signal and tap again, like a person.
- **Connections** (`net.py`): `wifi`, `store-4g`, `weak` (slow uploads, drops, lost replies),
  `flapping` (offline spells), `lost-response` (the server handles it, the reply never
  arrives). The live stream drops too.
- **The host bot** creates the game and teams, runs the rounds (ending them early, so a game
  takes minutes), adds time and points, kicks players, rotates links, and at the end decides
  whatever waits for review and overrules the judge where it disagreed with the intent.
- **Browser phones** (`--witnesses N`, in `happy` and `bad-network`): Playwright Chromium at
  phone size, throttled, joining through the UI. At the end their Board must match the server.
- Games are titled `[sim] …`, listed in `sim/.ledger.jsonl` (git-ignored) and deleted when the
  scenario ends (`DELETE /api/games/{id}` with the game's admin token).

## What it checks

| Check | |
|---|---|
| `scores-match-rules` | Final board vs an independent scorer written from the rules in docs/ROADMAP.md (latest answer counts, races, guesses, hunts, hints, adjustments, double rounds) |
| `views-agree` | Board = results + host points − hints; each team's own view = results |
| `no-leaks` | As a stranger: no answers, hints, solutions, criteria, tokens, the join code or photo URLs of open rounds; no other team's typed answers; mid-round and at the end |
| `reveal-at-end` | "Result at the end" answers stay hidden on the board and in the team's view while the round runs |
| `answers-kept`, `idempotency` | Every acknowledged answer is stored; duplicates from lost replies are counted |
| `judging-finishes` | Nothing is left "checking" |
| `live-updates` | Every connected phone gets a ping within 15 s of every change (p50/p95 in the report) |
| `phones-converge`, `browser-board` | After the last change, every phone (and browser) shows the server's board without a reload |
| `expected-status` | Locks, deadlines, bad input, auth: the status the API should return |
| `no-5xx` | Any server error |

The judge table lists every answer the model or catalogue decided, what the sim meant it to be,
and the reason given; ❗ marks a disagreement.

## Scenarios

| Scenario | |
|---|---|
| `happy` | 3 teams of 4 play everything right; a hint, host points |
| `changing-answers` | Wrong→right, right→wrong, changing a locked find, changing while checking, borderline answers and prompt injection for the judge |
| `races` | Teams racing for the same find in the same instant; 4 teammates colliding; tied guesses |
| `host-chaos` | Same-name joins, racing team starts, a player picking a team while the host moves them, kicks, deleting teams, +5 min, ending a round while photos are judged, answering after the end, adjustments and undo |
| `bad-input` | Blank/long answers, numbers in words, wrong photo types and counts, 10 MB+, PDFs, broken JPEGs, missing/wrong tokens, players calling host endpoints, bad joins, late answers |
| `photo-judging` | Blurry tag (retake), a tag whose price disagrees with the catalogue (host), valid and wrong items, two-photo hunts |
| `bad-network` | 5 teams of 4 (20 phones) on mixed connections play the whole game |
| `reconnect-storm` | All 20 phones lose signal together, then come back and answer in the same second |
| `deadline` (slow, opt-in) | Waits out the 10-minute warm-up and answers around the deadline |

## Running against production

It's a real load on the one production process (SQLite, in-memory live updates), and every
phone connected to *any* game gets a ping for each sim change. Don't run it while a real game
is on. The LLM judge is real, so it costs OpenRouter credits (a few hundred calls a run).
