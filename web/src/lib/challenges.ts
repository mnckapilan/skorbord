import type { GameView, PublicChallenge, PublicRound } from './api'

export const DEFAULT_POINTS = 1

/** What a correct answer is worth, doubled in a double points round. Mirrors the backend. */
export const pointsFor = (round: PublicRound, challenge: PublicChallenge) =>
  (challenge.points ?? DEFAULT_POINTS) * (round.double_points ? 2 : 1)

/** The round whose challenges to show: the running one, else the last one that started. */
export function shownRound(game: GameView): PublicRound | null {
  const { clock, rounds } = game
  switch (clock.phase) {
    case 'lobby':
      return null
    case 'playing':
      return rounds.find((r) => r.id === clock.round_id) ?? null
    case 'break': {
      const next = rounds.findIndex((r) => r.id === clock.next_round_id)
      return rounds[next - 1] ?? null
    }
    case 'finished':
      return rounds.at(-1) ?? null
  }
}

/** Answers can only be sent for a quiz challenge in the running round. */
export const isOpen = (game: GameView, round: PublicRound, challenge: PublicChallenge) =>
  challenge.type === 'quiz' &&
  game.clock.phase === 'playing' &&
  game.clock.round_id === round.id
