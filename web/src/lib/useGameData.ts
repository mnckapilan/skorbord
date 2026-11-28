import { useQuery } from '@tanstack/react-query'
import { answersByChallenge } from './challenges'
import { gameQuery, leaderboardQuery, mySubmissionsQuery } from './queries'
import { getSession } from './session'

/** The game, the public leaderboard and, for a player of this game, their team's submissions. */
export function useGameData(gameId: string) {
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const game = useQuery(gameQuery(gameId))
  const board = useQuery(leaderboardQuery(gameId))
  const submissions = useQuery({
    ...mySubmissionsQuery(mine?.token ?? ''),
    enabled: mine !== null,
  })
  return { mine, game, board, submissions, answers: answersByChallenge(board.data) }
}
