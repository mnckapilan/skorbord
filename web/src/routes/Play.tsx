import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { ChallengeCard } from '@/components/ChallengeCard'
import { ErrorScreen } from '@/components/ErrorScreen'
import { RoundList } from '@/components/RoundList'
import { Screen } from '@/components/Screen'
import { StatusCard } from '@/components/StatusCard'
import { isOpen, shownRound } from '@/lib/challenges'
import { gameQuery, mySubmissionsQuery } from '@/lib/queries'
import { getSession } from '@/lib/session'

export function Play() {
  const { gameId = '' } = useParams()
  const { data, error, isPending, refetch } = useQuery(gameQuery(gameId))
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const submissions = useQuery({
    ...mySubmissionsQuery(mine?.token ?? ''),
    enabled: mine !== null,
  })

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

  const round = shownRound(data)
  return (
    <Screen title={data.title}>
      <StatusCard game={data} />
      {round && (
        <section className="space-y-4" aria-labelledby="challenges-heading">
          <h2 id="challenges-heading" className="text-2xl">
            {round.title}
          </h2>
          <ul className="space-y-4">
            {round.challenges.map((c) => (
              <li key={c.id}>
                <ChallengeCard
                  gameId={gameId}
                  round={round}
                  challenge={c}
                  submission={submissions.data?.find((s) => s.challenge_id === c.id)}
                  open={isOpen(data, round, c)}
                />
              </li>
            ))}
          </ul>
        </section>
      )}
      <RoundList rounds={data.rounds} currentId={data.clock.round_id} />
    </Screen>
  )
}
