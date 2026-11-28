import type {
  GameView,
  Leaderboard,
  MySubmission,
  PublicChallenge,
  PublicRound,
  TeamAnswer,
} from './api'

export const DEFAULT_POINTS = 1
/** The best team's points in a price hunt (others get less). Mirrors the backend. */
export const PRICE_HUNT_POINTS = 5

/**
 * What a correct answer is worth (the most a price hunt can give), doubled in a double points
 * round. Mirrors the backend.
 */
export const pointsFor = (round: PublicRound, challenge: PublicChallenge) =>
  (challenge.points ??
    (challenge.type === 'price_hunt' ? PRICE_HUNT_POINTS : DEFAULT_POINTS)) *
  (round.double_points ? 2 : 1)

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
    challenge.type === 'price_hunt')

/** Quiz, item-number and photo challenges can be answered; the rest are visible stubs. */
export const isPlayable = (challenge: PublicChallenge) =>
  challenge.type === 'quiz' || challenge.type === 'item' || takesPhoto(challenge)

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
