import { useQuery } from '@tanstack/react-query'
import type { GameView } from './api'
import { gameQuery } from './queries'
import { getSession } from './session'

/** The id of the team a player is in, from the game view (none if they haven't picked one). */
export const teamOf = (game: GameView | undefined, playerId: string): string | null =>
  game?.teams.find((t) => t.players.some((p) => p.id === playerId))?.id ?? null

/**
 * You on this phone, for this game: your session (null if you haven't joined it here) and
 * your team, kept live by the game view so a switch shows everywhere at once.
 */
export function useMyTeam(gameId: string) {
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const game = useQuery({ ...gameQuery(gameId), enabled: mine !== null })
  return { mine, teamId: mine ? teamOf(game.data, mine.playerId) : null }
}
