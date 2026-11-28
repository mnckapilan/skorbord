import { useState, type SubmitEvent } from 'react'
import { TeamPlayers } from '@/components/admin/TeamPlayers'
import { TeamRow } from '@/components/admin/TeamRow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { addTeam, type AdminView } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

/** Teams as the players made them (the host can add, edit, delete and move people too). */
export function TeamsSection({
  view,
  gameId,
  token,
}: {
  view: AdminView
  gameId: string
  token: string
}) {
  const { teams, unassigned } = view
  const [name, setName] = useState('')
  const add = useAdminAction(() => addTeam(gameId, token, name.trim()))

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    add.mutate(undefined, { onSuccess: () => setName('') })
  }

  return (
    <section className="space-y-3">
      <h2 className="text-xl">Teams</h2>
      {teams.length === 0 && (
        <p>No teams yet. Players start their own, or add one here.</p>
      )}
      {unassigned.length > 0 && (
        <Card className="bg-main">
          <CardHeader>
            <CardTitle className="text-xl">Not in a team</CardTitle>
          </CardHeader>
          <CardContent>
            <TeamPlayers
              players={unassigned}
              teamName="Not in a team"
              teamId={null}
              teams={teams}
              gameId={gameId}
              token={token}
            />
          </CardContent>
        </Card>
      )}
      {teams.map((t) => (
        <TeamRow key={t.id} team={t} teams={teams} gameId={gameId} token={token} />
      ))}
      <form onSubmit={submit} className="space-y-2">
        <label htmlFor="new-team" className="block font-heading">
          New team name
        </label>
        <Input
          id="new-team"
          value={name}
          maxLength={40}
          onChange={(e) => setName(e.target.value)}
        />
        <Button
          type="submit"
          variant="neutral"
          className="w-full"
          disabled={add.isPending || name.trim() === ''}
        >
          Add team
        </Button>
      </form>
    </section>
  )
}
