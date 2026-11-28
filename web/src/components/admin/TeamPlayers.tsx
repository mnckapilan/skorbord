import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { kickPlayer, type PlayerView } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

/** A team's roster for the host, with a remove button per player. */
export function TeamPlayers({
  players,
  teamName,
  gameId,
  token,
}: {
  players: PlayerView[]
  teamName: string
  gameId: string
  token: string
}) {
  const kick = useAdminAction((id: string) => kickPlayer(gameId, token, id))

  if (players.length === 0) return <p>Nobody has joined yet.</p>
  return (
    <ul aria-label={`${teamName} players`} className="divide-y-3 divide-border">
      {players.map((p) => (
        <li key={p.id} className="flex min-h-14 items-center justify-between gap-2">
          <span className="text-lg">{p.name}</span>
          {/* Small to look at; the ::after extends the tap target to 56px. */}
          <Button
            variant="neutral"
            size="icon-xs"
            className="relative mr-3 after:absolute after:-inset-3 after:content-['']"
            aria-label={`Remove ${p.name}`}
            disabled={kick.isPending}
            onClick={() => {
              if (window.confirm(`Remove ${p.name} from the game?`)) kick.mutate(p.id)
            }}
          >
            <X aria-hidden />
          </Button>
        </li>
      ))}
    </ul>
  )
}
