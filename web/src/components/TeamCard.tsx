import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import type { TeamView } from '@/lib/api'

export function TeamCard({
  team,
  showPlayers = true,
}: {
  team: TeamView
  showPlayers?: boolean
}) {
  return (
    <Card>
      <CardHeader style={{ borderLeft: `1.5rem solid ${team.color}` }}>
        <CardTitle className="text-xl">{team.name}</CardTitle>
        <p className="text-sm">
          {team.players.length} {team.players.length === 1 ? 'player' : 'players'}
        </p>
      </CardHeader>
      {showPlayers && team.players.length > 0 && (
        <CardContent>
          <ul className="list-inside list-disc">
            {team.players.map((p) => (
              <li key={p.id}>{p.name}</li>
            ))}
          </ul>
        </CardContent>
      )}
    </Card>
  )
}
