import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { TeamCard } from '@/components/TeamCard'
import { ApiError } from '@/lib/api'
import { gameQuery, meQuery } from '@/lib/queries'
import { clearSession, getSession } from '@/lib/session'

export function Team() {
  const { gameId = '' } = useParams()
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const me = useQuery({ ...meQuery(mine?.token ?? ''), enabled: mine !== null })
  const game = useQuery(gameQuery(gameId))

  const kicked = me.error instanceof ApiError && me.error.status === 401
  useEffect(() => {
    if (kicked) clearSession()
  }, [kicked])

  if (!mine) {
    return (
      <Screen title="Team">
        <p>
          You haven&apos;t joined this game on this phone. Open your team&apos;s join
          link.
        </p>
        <Link to={`/g/${gameId}`} className="underline">
          Back to the game
        </Link>
      </Screen>
    )
  }
  if (kicked) {
    return <ErrorScreen title="Team" message="You were removed from this game." />
  }
  if (me.error ?? game.error) {
    return <ErrorScreen title="Team" message={(me.error ?? game.error)!.message} />
  }
  const team = game.data?.teams.find((t) => t.id === mine.teamId)
  if (!team) return <Screen title="Team" />

  return (
    <Screen title={team.name}>
      {me.data && <p className="text-lg">Playing as {me.data.name}</p>}
      <TeamCard team={team} />
    </Screen>
  )
}
