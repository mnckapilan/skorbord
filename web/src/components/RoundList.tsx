import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { PublicRound } from '@/lib/api'
import { cn } from '@/lib/utils'

export function RoundList({
  rounds,
  currentId,
}: {
  rounds: PublicRound[]
  currentId: string | null
}) {
  return (
    <ul className="space-y-4">
      {rounds.map((round) => (
        <li key={round.id} aria-current={round.id === currentId ? 'step' : undefined}>
          <Card className={cn(round.id === currentId && 'bg-main text-main-foreground')}>
            <CardHeader>
              <CardTitle>{round.title}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              <Badge variant="neutral">{round.minutes} min</Badge>
              {round.double_points && <Badge>Double points</Badge>}
            </CardContent>
          </Card>
        </li>
      ))}
    </ul>
  )
}
