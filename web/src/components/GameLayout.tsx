import { useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useParams } from 'react-router-dom'
import { GameBar, type MyScore } from '@/components/GameBar'
import { Moment, type MomentContent } from '@/components/motion/Moment'
import { Screen } from '@/components/Screen'
import { TabBar } from '@/components/TabBar'
import { buttonVariants } from '@/components/ui/button'
import { ApiError, type Clock, type GameView } from '@/lib/api'
import { backFor } from '@/lib/back'
import { InGameBar, ShowsTabs } from '@/lib/gameBar'
import { useLiveDown } from '@/lib/live'
import { gameQuery, leaderboardQuery } from '@/lib/queries'
import { useMyTeam } from '@/lib/myTeam'
import { clearSession, forgetAdminToken, getSession } from '@/lib/session'
import { useGameToasts } from '@/lib/useGameToasts'

/**
 * Everything under /g/:gameId: the top bar (when it has something to show), the screen, and the
 * tab bar on the top-level screens only. Inside a round, a challenge or the results there's a
 * back button instead, and the top bar carries your team's score (it opens the board).
 */
export function GameLayout() {
  const { gameId = '' } = useParams()
  const { pathname } = useLocation()
  const game = useQuery(gameQuery(gameId))
  const back = backFor(pathname, game.data)
  const clock = game.data?.clock.phase === 'playing' ? game.data.clock : null
  const liveDown = useLiveDown()
  const score = useMyScore(gameId, back !== null)
  const { teamId } = useMyTeam(gameId)
  useGameToasts(gameId, teamId)
  const bar = back !== null || clock !== null || liveDown
  const tabs = back === null
  const [moment, setMoment] = useClockMoments(game.data)
  const clear = useCallback(() => setMoment(null), [setMoment])
  if (game.error instanceof ApiError && game.error.status === 404) {
    return <GameGone gameId={gameId} />
  }
  return (
    <InGameBar.Provider value={bar}>
      <ShowsTabs.Provider value={tabs}>
        {bar && <GameBar gameId={gameId} back={back} clock={clock} score={score} />}
        <Outlet />
        {tabs && <TabBar gameId={gameId} />}
        <Moment moment={moment} onDone={clear} />
      </ShowsTabs.Provider>
    </InGameBar.Provider>
  )
}

/** A link to a game that was deleted (or never existed): forget it here and offer the way home. */
function GameGone({ gameId }: { gameId: string }) {
  useEffect(() => {
    if (getSession()?.gameId === gameId) clearSession()
    forgetAdminToken(gameId)
  }, [gameId])
  return (
    <Screen title="Game not found">
      <p role="alert">This game has ended or was deleted.</p>
      <Link to="/" className={buttonVariants({ size: 'xl', className: 'w-full' })}>
        Go home
      </Link>
    </Screen>
  )
}

/** Your team's rank and points, for the top bar, while the tabs (and so the Board) are hidden. */
function useMyScore(gameId: string, wanted: boolean): MyScore | null {
  const { teamId } = useMyTeam(gameId)
  const board = useQuery({
    ...leaderboardQuery(gameId),
    enabled: wanted && teamId !== null,
  })
  if (!wanted || !teamId) return null
  const team = board.data?.teams.find((t) => t.team_id === teamId)
  return team ? { rank: team.rank, points: team.points, color: team.color } : null
}

/** "Round 2 · GO!" when a round starts and "Time's up" when one ends, seen live (not on load). */
function useClockMoments(game: GameView | undefined) {
  const [moment, setMoment] = useState<MomentContent | null>(null)
  const last = useRef<Clock | null>(null)
  const clock = game?.clock
  useEffect(() => {
    if (!clock || !game) return
    const before = last.current
    last.current = clock
    if (!before) return
    const startedRound =
      clock.phase === 'playing' &&
      (before.phase !== 'playing' || before.round_id !== clock.round_id)
    if (startedRound) {
      const index = game.rounds.findIndex((r) => r.id === clock.round_id)
      const round = game.rounds[index]
      setMoment({
        key: `go-${clock.round_id}-${clock.round_started_at}`,
        kicker: round ? `Round ${index + 1} · ${round.title}` : 'New round',
        title: 'GO!',
        tone: 'go',
      })
    } else if (before.phase === 'playing' && clock.phase !== 'playing') {
      setMoment({
        key: `stop-${before.round_id}`,
        kicker: clock.phase === 'finished' ? 'Game over' : 'Pens down',
        title: "Time's up",
        tone: 'stop',
      })
    }
  }, [clock, game])
  return [moment, setMoment] as const
}
