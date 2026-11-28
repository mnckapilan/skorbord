import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { TeamCard } from '@/components/TeamCard'
import { gameQuery } from '@/lib/queries'

export function Board() {
  const { gameId = '' } = useParams()
  const { data, error, isPending } = useQuery(gameQuery(gameId))
  if (isPending) return <Screen title="Board" />
  if (error) return <ErrorScreen title="Board" message={error.message} />
  return (
    <Screen title="Board">
      {data.teams.length === 0 && <p>No teams yet. Scores will show up here.</p>}
      {data.teams.map((t) => (
        <TeamCard key={t.id} team={t} />
      ))}
    </Screen>
  )
}
