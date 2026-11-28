import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Countdown } from '@/components/Countdown'
import { endRound, extendRound, startNextRound, type GameView } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

export function ClockSection({
  game,
  token,
  hasTeams,
}: {
  game: GameView
  token: string
  hasTeams: boolean
}) {
  const { clock, rounds } = game
  const start = useAdminAction(() => startNextRound(game.id, token))
  const end = useAdminAction(() => endRound(game.id, token))
  const extend = useAdminAction(() => extendRound(game.id, token, 5))
  const title = (id: string | null) => rounds.find((r) => r.id === id)?.title ?? ''

  const status = {
    lobby: 'Not started',
    playing: `Playing: ${title(clock.round_id)}`,
    break: 'Break',
    finished: 'Game over',
  }[clock.phase]

  return (
    <section className="space-y-3">
      <h2 className="text-xl">Clock</h2>
      <Card>
        <CardHeader>
          <CardTitle>{status}</CardTitle>
        </CardHeader>
        {clock.phase === 'playing' && (
          <CardContent className="space-y-3">
            <Countdown key={clock.deadline} clock={clock} gameId={game.id} />
            <Button
              variant="neutral"
              className="w-full"
              disabled={extend.isPending}
              onClick={() => extend.mutate()}
            >
              +5 min
            </Button>
          </CardContent>
        )}
      </Card>
      {(clock.phase === 'lobby' || clock.phase === 'break') && (
        <StickyBar aboveTabs>
          {!hasTeams && <p className="text-center text-sm">Add a team to start.</p>}
          <Button
            size="xl"
            className="w-full"
            disabled={start.isPending || !hasTeams}
            onClick={() => start.mutate()}
          >
            Start {title(clock.next_round_id)}
          </Button>
        </StickyBar>
      )}
      {clock.phase === 'playing' && (
        <StickyBar aboveTabs>
          <Button
            size="xl"
            className="w-full"
            disabled={end.isPending}
            onClick={() => end.mutate()}
          >
            End round now
          </Button>
        </StickyBar>
      )}
    </section>
  )
}
