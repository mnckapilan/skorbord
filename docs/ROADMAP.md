# Skorbord roadmap

Where the app stands and what comes next. Update this when a milestone lands or a game rule
changes. Architecture rules and conventions live in `CLAUDE.md`; this file is about product
scope.

_Last updated: 2026-11-28 (M1–M3 merged; LLM judging for text answers in progress)._

## How the game works today

- **Content is code.** `backend/src/skorbord/game.py` defines the rounds and their challenges,
  shared by every game. The current content is a **placeholder** (sample "Store Showdown"); the
  real questions still need writing.
- **Games are created in the app.** Whoever creates a game is its host (per-game admin link).
  The host adds teams and sends each team its invite link; players join with just a name.
- **Rounds run on a timer.** The host starts each round. All of a round's challenges are open at
  once and teams answer them **in any order** until the countdown ends (or the host ends it
  early or adds 5 minutes). Between rounds there's a break; after the last round the game is over.
- **One answer per team per challenge**; any teammate can answer and the first one locks it.
- **Scores are derived**, never stored. Points = the challenge's `points` (default 1), doubled
  in double-points rounds.

## Done

### M1: join with a link
- Create a game, add teams, copy each team's invite link (`/join/<code>`), join with a name.
- Names are unique per game; links can be regenerated; the host can remove players.

### M2: host screen and round clock
- Host screen (`/g/<id>/admin`): teams with their rosters (add, rename, recolour, delete),
  copy invite / admin links, start next round, end round early, +5 min.
- Live countdown on every phone, corrected for phone clock skew; server decides all times.
- `ADMIN_KEY` works as admin for any game (recovery if the host loses their phone).

### M3: quiz answers, scoring and live progress
- **Quiz challenges are playable.** Auto-checked against `answer` / `accepted`, ignoring case,
  punctuation and extra spaces ("Aisle 7." = "aisle 7").
- **Play tab = rounds.** Big live-round card (countdown, your team's progress, every team's
  answered count); finished rounds can be reviewed; upcoming rounds hide their challenges.
- **Round screen.** Numbered challenges (number = place in the round, stable), kind icon
  (text / number / photo), points on the right, chips for other teams that got it right.
  Answered challenges sink to the bottom.
- **Challenge screen.** Answer input, result, and an "Other teams" list (never their answer text).
- **Board.** Ranked teams with shared ranks on ties; your team highlighted.
- Photo and number challenges are **visible stubs** (disabled "Take photo" / number input).

### Judging slice 1: text answers judged by an LLM
- Quiz answers that aren't an exact match are judged by an LLM via OpenRouter
  (`JUDGE_MODEL`, default `deepseek/deepseek-v4.1-flash-1017`) in the background: players see
  "Checking…" for a second or two, then ✓/✗. Lenient on spelling and wording, strict on
  substance; prompt injection is treated as wrong.
- Per-challenge `judge: "llm" | "exact"` and optional private `criteria` in `game.py`.
- Verdicts are stored once (`judgements` table). Priority: host decision > exact match > model.
  `unsure` / errors / no API key -> "Host check".
- Host screen **Judging** log: every text answer with the model's verdict and reason,
  Approve / Reject / Clear. Reasons never reach players.
- Config: `OPENROUTER_API_KEY` (local `.env`, Railway variable in production).

## Next

The plan changed from host review to **mostly automated judging** with the LLM:

### Judging slice 2: photo uploads + end-of-game gallery
- Resize on the phone (~1600px JPEG, quality 0.7), upload, store under `DATA_DIR/photos`,
  serve at `/photos/*` (never runtime-cached by the service worker).
- `judge: "none"` photos (selfies, creative shots) count as soon as they're uploaded; the host
  can still reject.
- Nobody sees other teams' photos during the game; a gallery opens for everyone when the game
  is finished.

### Judging slice 3: photos judged by the LLM
- Vision model (DeepSeek V4.1 Flash takes images) checks photos against private `criteria`
  ("a price tag under €5 on a red item"). Rejected photos can be retried; text stays final.
- `first_correct`: the earliest submission (server time) that ends up correct gets
  `points_split[0]`, others `points_split[1]`.

### M4 (now folded into the judging slices): host review queue and `first_correct`
- Host screen lists submissions; approve / reject (sets `approved` / `rejected`, which already
  overrides the quiz auto-check in scoring).
- `first_correct`: the earliest submission (server time) that ends up approved gets
  `points_split[0]`, other approved teams get `points_split[1]`, even if approved out of order.
- Players see "waiting for the host" while a submission is pending.
- Decide: can the host re-open a rejected challenge for that team so they can try again?

### M5: photos
- Resize on the phone before upload (~1600px JPEG, quality 0.7), store under
  `DATA_DIR/photos`, serve at `/photos/*` (never runtime-cached by the service worker).
- Turns the "Take photo" stub into a real camera/upload flow with progress and retry.
- Host review queue shows the photo. Players never see other teams' photos during the game.
- Test on a real phone over store Wi-Fi / 4G early: this is the riskiest milestone.

### M6: number answers, `guess` and `best_by_deadline`
- Number input (`inputMode="decimal"`).
- `guess`: closest to `answer` wins (decide: ties, and whether others get anything).
- `best_by_deadline`: scored at the deadline, `rank` highest/lowest wins; when `rank` is not
  set, the host picks the winner (`winner` status). Photo or number per the challenge's `kind`.
- After this every challenge type is playable and the "Soon" stubs disappear.

### M7: reveal and recap
- When a round ends: reveal correct answers, winners and (optionally) photos for that round.
- End-of-game screen: final standings, per-round breakdown, photo gallery.

### M8: game-day hardening
- PWA install, SSE reconnect + catch-up, clear offline and upload errors.
- Host undo / point adjustment for mistakes.
- Rehearsal: a seed script with 12 fake players running a full game.
- Back up `/data` before the event.

## Also needed

- **Real content.** Write the actual rounds and challenges in `game.py` (4–8 per round fits
  90 minutes better than the current 2–4). Decide which are photo, number or text.
- **Delete / archive a game.** Not possible yet; test games accumulate in production.
- **Team screen.** Still the M1 roster view; could show your team's answers per round.
- **Challenge screen consistency.** Cards only show teams that got it right; the challenge
  screen still lists every team's status (including wrong). Decide whether to match.
