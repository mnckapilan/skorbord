import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { RoundList } from '@/components/RoundList'
import { Screen } from '@/components/Screen'
import { StatusCard } from '@/components/StatusCard'
import { gameQuery } from '@/lib/queries'

export function Play() {
  const { gameId = '' } = useParams()
  const { data, error, isPending, refetch } = useQuery(gameQuery(gameId))

  if (isPending) return <Screen title="Loading…" />
  if (error) {
    return (
      <ErrorScreen
        title="Couldn't load the game"
        message={error.message}
        onRetry={() => void refetch()}
      />
    )
  }

  return (
    <Screen title={data.title}>
      <StatusCard game={data} />
      <RoundList rounds={data.rounds} currentId={data.clock.round_id} />
    </Screen>
  )
}
