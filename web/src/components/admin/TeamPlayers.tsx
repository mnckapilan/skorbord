import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { kickPlayer, movePlayer, type AdminTeam, type PlayerView } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

/** A roster for the host: move a player to another team (any time), or remove them. */
export function TeamPlayers({
  players,
  teamName,
  teamId,
  teams,
  gameId,
  token,
  empty = 'Nobody has joined yet.',
}: {
  players: PlayerView[]
  teamName: string
  /** The team these players are in; null for players without one. */
  teamId: string | null
  teams: AdminTeam[]
  gameId: string
  token: string
  empty?: string
}) {
  const kick = useAdminAction((id: string) => kickPlayer(gameId, token, id))
  const move = useAdminAction((v: { player: string; team: string }) =>
    movePlayer(gameId, token, v.player, v.team),
  )
  const targets = teams.filter((t) => t.id !== teamId)

  if (players.length === 0) return <p>{empty}</p>
  return (
    <ul aria-label={`${teamName} players`} className="divide-y-3 divide-border">
      {players.map((p) => (
        <li key={p.id} className="flex min-h-14 items-center gap-2 py-1">
          <span className="min-w-0 flex-1 truncate text-lg">{p.name}</span>
          {targets.length > 0 && (
            <select
              aria-label={`Move ${p.name} to`}
              value=""
              disabled={move.isPending}
              onChange={(e) => move.mutate({ player: p.id, team: e.target.value })}
              className="h-12 max-w-36 rounded-base border-3 border-border bg-secondary-background px-2 text-base font-heading"
            >
              <option value="" disabled>
                Move to…
              </option>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          )}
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
