import { useQuery } from '@tanstack/react-query'
import { Screen } from '@/components/Screen'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { gameQuery } from '@/lib/queries'

export function Play() {
  const { data, error, isPending, refetch } = useQuery(gameQuery)

  if (isPending) return <Screen title="Loading…" />

  if (error) {
    return (
      <Screen title="Couldn't load the game">
        <p role="alert">{error.message}</p>
        <Button size="xl" className="w-full" onClick={() => void refetch()}>
          Try again
        </Button>
      </Screen>
    )
  }

  return (
    <Screen title={data.title}>
      <ul className="space-y-4">
        {data.rounds.map((round) => (
          <li key={round.id}>
            <Card>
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
    </Screen>
  )
}
