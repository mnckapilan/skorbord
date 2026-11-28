import type {
  GameView,
  Leaderboard,
  MySubmission,
  PublicChallenge,
  PublicRound,
  TeamAnswer,
} from './api'

export const DEFAULT_POINTS = 10
/** The best team's points in a price hunt (others get less). Mirrors the backend. */
export const PRICE_HUNT_POINTS = 50

/** The most a correct answer can score before doubling. Mirrors the backend. */
function basePoints(challenge: PublicChallenge) {
  // Guesses: the closest team's points; races: the first team's.
  const top = challenge.places?.[0] ?? challenge.points_split?.[0]
  if (top !== undefined) return top
  return (
    challenge.points ??
    (challenge.type === 'price_hunt' ? PRICE_HUNT_POINTS : DEFAULT_POINTS)
  )
}

/**
 * What a correct answer is worth (the most a price hunt, guess or race can give), doubled in a
 * double points round. Mirrors the backend.
 */
export const pointsFor = (round: PublicRound, challenge: PublicChallenge) =>
  basePoints(challenge) * (round.double_points ? 2 : 1)

const ORDINALS = ['1st', '2nd', '3rd']
const ordinal = (n: number) => ORDINALS[n - 1] ?? `${n}th`

/**
 * What each finishing place in a race is worth, e.g. "1st 30 · 2nd 20 · then 10". Null for a
 * challenge that isn't a race, or one where every team scores the same.
 */
export function racePlaces(challenge: PublicChallenge): string | null {
  const places = challenge.points_split
  if (!places || places[0] === places[places.length - 1]) return null
  const parts = places.map((p, i) =>
    i === places.length - 1 ? `then ${p}` : `${ordinal(i + 1)} ${p}`,
  )
  return parts.join(' · ')
}

/** Whether teams compete for the points: the best price, the closest guess, the first right. */
export const isCompared = (challenge: PublicChallenge) =>
  challenge.type === 'price_hunt' ||
  challenge.type === 'guess' ||
  Boolean(challenge.points_split)

/** How many photos a photo challenge takes, with what each should show. */
export const photoLabels = (challenge: PublicChallenge): (string | null)[] =>
  challenge.photos.length > 0 ? challenge.photos : [null]

export type RoundStatus = 'upcoming' | 'live' | 'done'

/** Where a round is in the game: not started, running now, or over. */
export function roundStatus(game: GameView, roundId: string): RoundStatus {
  const { clock, rounds } = game
  const index = (id: string | null) => rounds.findIndex((r) => r.id === id)
  const at = index(roundId)
  switch (clock.phase) {
    case 'lobby':
      return 'upcoming'
    case 'playing':
      return at === index(clock.round_id)
        ? 'live'
        : at < index(clock.round_id)
          ? 'done'
          : 'upcoming'
    case 'break':
      return clock.next_round_id !== null && at >= index(clock.next_round_id)
        ? 'upcoming'
        : 'done'
    case 'finished':
      return 'done'
  }
}

/** Whether teams answer with a photo upload. Mirrors the backend's `takes_photo`. */
export const takesPhoto = (challenge: PublicChallenge) =>
  challenge.kind === 'photo' &&
  (challenge.type === 'first_correct' ||
    challenge.type === 'best_by_deadline' ||
    challenge.type === 'price_hunt' ||
    challenge.type === 'item')

/** Whether teams answer with a photo of a price tag (it's read and looked up). */
export const takesTag = (challenge: PublicChallenge) =>
  takesPhoto(challenge) && (challenge.type === 'price_hunt' || challenge.type === 'item')

/** Quiz, item, guess and photo challenges can be answered; the rest are visible stubs. */
export const isPlayable = (challenge: PublicChallenge) =>
  challenge.type === 'quiz' ||
  challenge.type === 'item' ||
  challenge.type === 'guess' ||
  takesPhoto(challenge)

/** Answers can only be sent for a playable challenge in the running round. */
export const isOpen = (game: GameView, round: PublicRound, challenge: PublicChallenge) =>
  isPlayable(challenge) && roundStatus(game, round.id) === 'live'

/** Your team's answered count and points in one round. */
export function teamProgress(round: PublicRound, submissions: MySubmission[]) {
  const ids = new Set(round.challenges.map((c) => c.id))
  const mine = submissions.filter((s) => ids.has(s.challenge_id))
  return {
    done: mine.length,
    total: round.challenges.length,
    points: mine.reduce((sum, s) => sum + s.points, 0),
  }
}

/** Every team's answer per challenge id, in submission order. */
export function answersByChallenge(board: Leaderboard | undefined) {
  return new Map<string, TeamAnswer[]>(
    (board?.challenges ?? []).map((c) => [c.challenge_id, c.answers]),
  )
}

/** Whether `teamId` holds first place on a race, by the board's answers for it. */
export const isFirst = (answers: TeamAnswer[] | undefined, teamId: string | null) =>
  teamId !== null && (answers ?? []).some((a) => a.team_id === teamId && a.first)

/** How many of a round's challenges a team has answered. */
export const answeredCount = (
  round: PublicRound,
  answers: Map<string, TeamAnswer[]>,
  teamId: string,
) =>
  round.challenges.filter((c) => answers.get(c.id)?.some((a) => a.team_id === teamId))
    .length

/**
 * A round's challenges for display: each keeps its number (its place in the round, so teams can
 * say "number 3"), but the ones your team has answered sink to the bottom.
 */
export function numberedChallenges(round: PublicRound, submissions: MySubmission[] = []) {
  const answered = new Set(submissions.map((s) => s.challenge_id))
  const numbered = round.challenges.map((c, i) => ({
    c,
    number: i + 1,
    done: answered.has(c.id),
  }))
  return [...numbered.filter((x) => !x.done), ...numbered.filter((x) => x.done)]
}

export type Tone = 'good' | 'bad' | 'neutral' | 'warn'

/** Badge colours for each tone. */
export const TONE: Record<Tone, string> = {
  good: 'bg-green-300',
  bad: 'bg-red-200',
  warn: 'bg-orange-300',
  neutral: 'bg-secondary-background',
}
export type AnswerStatus = { label: string; tone: Tone; busy?: boolean }

/**
 * How your team's answer stands, in a word or two. "Valid" (a hunt entry that counts, ranked
 * against the others) is kept apart from "Correct" (the right answer); "Saved" means the result
 * shows at the end.
 */
export function answerStatus(
  challenge: PublicChallenge,
  submission: Pick<MySubmission, 'result' | 'points'>,
): AnswerStatus {
  const hunt = challenge.type === 'price_hunt'
  switch (submission.result) {
    case 'hidden':
    case 'pending':
      return { label: 'Saved', tone: 'neutral' }
    case 'checking':
      return { label: 'Checking…', tone: 'neutral', busy: true }
    case 'review':
      return { label: 'Host check', tone: 'neutral' }
    case 'retake':
      return { label: 'Retake', tone: 'warn' }
    case 'correct':
      if (hunt) return { label: `✓ Valid +${submission.points}`, tone: 'good' }
      if (challenge.type === 'guess' && submission.points === 0)
        return { label: '✗ Not closest', tone: 'bad' }
      return { label: `✓ Correct +${submission.points}`, tone: 'good' }
    case 'incorrect':
      return { label: hunt ? '✗ Not valid' : '✗ Wrong', tone: 'bad' }
  }
}

/** When an answer can be changed, as a chip label. */
export const LOCK_LABEL = {
  never: 'Changeable',
  when_correct: 'Locks when correct',
  on_submit: 'One try',
} as const

/** When teams find out how they did, as a chip label. */
export const REVEAL_LABEL = {
  now: 'Checked at once',
  end: 'Result at the end',
} as const
