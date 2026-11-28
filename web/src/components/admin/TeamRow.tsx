import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { TeamPlayers } from '@/components/admin/TeamPlayers'
import { deleteTeam, updateTeam, type AdminTeam } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

export function TeamRow({
  team,
  teams,
  gameId,
  token,
}: {
  team: AdminTeam
  /** Every team, for moving players between them. */
  teams: AdminTeam[]
  gameId: string
  token: string
}) {
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(team.name)
  const [color, setColor] = useState(team.color)
  const save = useAdminAction(() => updateTeam(gameId, token, team.id, { name, color }))
  const remove = useAdminAction(() => deleteTeam(gameId, token, team.id))

  return (
    <Card>
      <CardHeader style={{ borderLeft: `1.5rem solid ${team.color}` }}>
        <CardTitle className="text-xl">{team.name}</CardTitle>
        <p className="text-sm">
          {team.players.length} {team.players.length === 1 ? 'player' : 'players'}
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        <TeamPlayers
          players={team.players}
          teamName={team.name}
          teamId={team.id}
          teams={teams}
          gameId={gameId}
          token={token}
        />
        {editing ? (
          <div className="space-y-2">
            <label className="block font-heading" htmlFor={`name-${team.id}`}>
              Team name
            </label>
            <Input
              id={`name-${team.id}`}
              value={name}
              maxLength={40}
              onChange={(e) => setName(e.target.value)}
            />
            <label className="block font-heading" htmlFor={`color-${team.id}`}>
              Colour
            </label>
            <Input
              id={`color-${team.id}`}
              type="color"
              className="h-14 p-1"
              value={color}
              onChange={(e) => setColor(e.target.value)}
            />
            <Button
              className="w-full"
              disabled={save.isPending || name.trim() === ''}
              onClick={() =>
                save.mutate(undefined, { onSuccess: () => setEditing(false) })
              }
            >
              Save team
            </Button>
          </div>
        ) : (
          <Button variant="neutral" className="w-full" onClick={() => setEditing(true)}>
            Edit team
          </Button>
        )}
        <Button
          variant="neutral"
          className="w-full"
          disabled={remove.isPending}
          onClick={() => {
            if (window.confirm(`Delete ${team.name}?`)) remove.mutate()
          }}
        >
          Delete team
        </Button>
      </CardContent>
    </Card>
  )
}
