import { useQuery } from '@tanstack/react-query'
import { Outlet, useLocation, useParams } from 'react-router-dom'
import { GameBar } from '@/components/GameBar'
import { TabBar } from '@/components/TabBar'
import { backFor } from '@/lib/back'
import { InGameBar } from '@/lib/gameBar'
import { useLiveDown } from '@/lib/live'
import { gameQuery } from '@/lib/queries'
import { getSession } from '@/lib/session'
import { useGameToasts } from '@/lib/useGameToasts'

/** Everything under /g/:gameId: the top bar (when it has something to show), screen, tab bar. */
export function GameLayout() {
  const { gameId = '' } = useParams()
  const { pathname } = useLocation()
  const game = useQuery(gameQuery(gameId))
  const back = backFor(pathname, game.data)
  const clock = game.data?.clock.phase === 'playing' ? game.data.clock : null
  const liveDown = useLiveDown()
  const session = getSession()
  useGameToasts(gameId, session?.gameId === gameId ? session.teamId : null)
  const bar = back !== null || clock !== null || liveDown
  return (
    <InGameBar.Provider value={bar}>
      {bar && <GameBar gameId={gameId} back={back} clock={clock} />}
      <Outlet />
      <TabBar gameId={gameId} />
    </InGameBar.Provider>
  )
}
