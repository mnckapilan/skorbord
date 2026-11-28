import { Countdown } from '@/components/Countdown'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { GameView } from '@/lib/api'

/** Phase-aware status: lobby, running round with countdown, break, finished. */
export function StatusCard({ game }: { game: GameView }) {
  const { clock, rounds } = game
  const title = (id: string | null) => rounds.find((r) => r.id === id)?.title ?? ''

  let heading: string
  let body: React.ReactNode = null
  switch (clock.phase) {
    case 'lobby':
      heading = 'Waiting for the host to start'
      break
    case 'playing':
      heading = title(clock.round_id)
      body = <Countdown key={clock.deadline} clock={clock} gameId={game.id} />
      break
    case 'break':
      heading = `Next up: ${title(clock.next_round_id)}`
      break
    case 'finished':
      heading = 'Game over'
      break
  }

  return (
    <Card className="bg-main text-main-foreground">
      <CardHeader>
        <CardTitle className="text-2xl">{heading}</CardTitle>
      </CardHeader>
      {body && <CardContent>{body}</CardContent>}
    </Card>
  )
}
