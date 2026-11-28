import { Outlet, useParams } from 'react-router-dom'
import { TabBar } from '@/components/TabBar'

/** Everything under /g/:gameId: the screen plus the tab bar. */
export function GameLayout() {
  const { gameId = '' } = useParams()
  return (
    <>
      <Outlet />
      <TabBar gameId={gameId} />
    </>
  )
}
