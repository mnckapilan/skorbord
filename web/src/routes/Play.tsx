import { Trophy } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { RoundCard } from '@/components/RoundCard'
import { RoundRow } from '@/components/RoundRow'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Card, CardContent } from '@/components/ui/card'
import { buttonVariants } from '@/components/ui/button'
import { roundStatus, teamProgress } from '@/lib/challenges'
import { winnerHeadline } from '@/lib/recap'
import { useGameData } from '@/lib/useGameData'

export function Play() {
  const { gameId = '' } = useParams()
  const { mine, game, board, submissions, answers } = useGameData(gameId)

  if (game.isPending) return <Screen title="Loading…" />
  if (game.error) {
    return (
      <ErrorScreen
        title="Couldn't load the game"
        message={game.error.message}
        onRetry={() => void game.refetch()}
      />
    )
  }

  const { clock, rounds } = game.data
  const live = rounds.find((r) => roundStatus(game.data, r.id) === 'live')
  const next = rounds.find((r) => r.id === clock.next_round_id)
  const progress = (round: (typeof rounds)[number]) =>
    mine && submissions.data ? teamProgress(round, submissions.data) : null

  return (
    <Screen title={game.data.title}>
      {clock.phase === 'lobby' && <Banner>Waiting for the host to start</Banner>}
      {clock.phase === 'break' && next && (
        <Banner>
          Break. Next up: {next.title}.{' '}
          <Link to={`/g/${gameId}/results`} className="underline">
            See the answers so far
          </Link>
        </Banner>
      )}
      {clock.phase === 'finished' && (
        <Card className="bg-main">
          <CardContent className="space-y-1 text-center">
            <p className="text-sm tracking-widest uppercase">Game over</p>
            <p className="text-2xl font-heading">
              {board.data ? winnerHeadline(board.data.teams) : 'Thanks for playing!'}
            </p>
            <p>Every answer, every photo and the awards are in the results.</p>
          </CardContent>
        </Card>
      )}
      <ul className="space-y-4">
        {rounds.map((round) => {
          const status = roundStatus(game.data, round.id)
          return (
            <li key={round.id}>
              {status === 'live' ? (
                <RoundCard
                  game={game.data}
                  round={round}
                  progress={progress(round)}
                  answers={answers}
                />
              ) : (
                <RoundRow
                  gameId={gameId}
                  round={round}
                  done={status === 'done'}
                  upNext={round.id === clock.next_round_id}
                  progress={progress(round)}
                />
              )}
            </li>
          )
        })}
      </ul>
      {clock.phase === 'finished' && (
        <StickyBar aboveTabs>
          <Link
            to={`/g/${gameId}/results`}
            className={buttonVariants({ size: 'xl', className: 'w-full' })}
          >
            <Trophy aria-hidden="true" /> See the results
          </Link>
        </StickyBar>
      )}
      {live && (
        <StickyBar aboveTabs>
          <Link
            to={`/g/${gameId}/r/${live.id}`}
            className={buttonVariants({ size: 'xl', className: 'w-full' })}
          >
            Open {live.title}
          </Link>
        </StickyBar>
      )}
    </Screen>
  )
}

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <Card className="bg-secondary-background">
      <CardContent className="font-heading">{children}</CardContent>
    </Card>
  )
}
