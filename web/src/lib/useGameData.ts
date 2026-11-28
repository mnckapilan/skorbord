import { useQuery } from '@tanstack/react-query'
import { answersByChallenge } from './challenges'
import { teamOf } from './myTeam'
import { gameQuery, leaderboardQuery, mySubmissionsQuery } from './queries'
import { getSession } from './session'

/**
 * The game, the public leaderboard and, for a player of this game, their team's submissions.
 * `mine` is you on this phone with your current team (`teamId` null until you pick one).
 */
export function useGameData(gameId: string) {
  const session = getSession()
  const game = useQuery(gameQuery(gameId))
  const mine =
    session?.gameId === gameId
      ? { ...session, teamId: teamOf(game.data, session.playerId) }
      : null
  const board = useQuery(leaderboardQuery(gameId))
  const submissions = useQuery({
    ...mySubmissionsQuery(mine?.token ?? ''),
    enabled: mine !== null,
  })
  return { mine, game, board, submissions, answers: answersByChallenge(board.data) }
}
