import { useParams } from 'react-router-dom'
import { ChallengeCard } from '@/components/ChallengeCard'
import { Countdown } from '@/components/Countdown'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { numberedChallenges, roundStatus, teamProgress } from '@/lib/challenges'
import { useGameData } from '@/lib/useGameData'

export function Round() {
  const { gameId = '', roundId = '' } = useParams()
  const { mine, game, submissions, answers } = useGameData(gameId)

  if (game.isPending) return <Screen title="Loading…" />
  if (game.error) return <ErrorScreen title="Round" message={game.error.message} />

  const round = game.data.rounds.find((r) => r.id === roundId)
  if (!round) return <ErrorScreen title="Round" message="There's no such round." />
  const status = roundStatus(game.data, round.id)
  if (status === 'upcoming') {
    return <ErrorScreen title={round.title} message="This round hasn't started yet." />
  }

  const progress = mine && submissions.data ? teamProgress(round, submissions.data) : null
  const ordered = numberedChallenges(round, submissions.data)
  const mineFor = (id: string) => submissions.data?.find((s) => s.challenge_id === id)
  return (
    <Screen
      title={round.title}
      back={{ to: `/g/${gameId}`, label: 'Rounds' }}
      aside={
        status === 'live' ? (
          <Countdown
            key={game.data.clock.deadline}
            clock={game.data.clock}
            gameId={gameId}
            className="text-2xl"
          />
        ) : (
          <span className="font-heading">Done</span>
        )
      }
    >
      {progress && (
        <p className="font-heading">
          Your team: {progress.done} of {progress.total} done
        </p>
      )}
      <ul className="space-y-4">
        {ordered.map(({ c, number }) => (
          <li key={c.id}>
            <ChallengeCard
              number={number}
              gameId={gameId}
              round={round}
              challenge={c}
              submission={mineFor(c.id)}
              live={roundStatus(game.data, round.id) === 'live'}
              teams={game.data.teams}
              answers={answers.get(c.id) ?? []}
              myTeamId={mine?.teamId ?? null}
            />
          </li>
        ))}
      </ul>
    </Screen>
  )
}
