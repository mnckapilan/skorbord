import { useState, type SubmitEvent } from 'react'
import { TeamRow } from '@/components/admin/TeamRow'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { addTeam, type AdminTeam } from '@/lib/api'
import { useAdminAction } from '@/lib/useAdminAction'

export function TeamsSection({
  teams,
  gameId,
  token,
}: {
  teams: AdminTeam[]
  gameId: string
  token: string
}) {
  const [name, setName] = useState('')
  const add = useAdminAction(() => addTeam(gameId, token, name.trim()))

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    add.mutate(undefined, { onSuccess: () => setName('') })
  }

  return (
    <section className="space-y-3">
      <h2 className="text-xl">Teams</h2>
      {teams.map((t) => (
        <TeamRow key={t.id} team={t} gameId={gameId} token={token} />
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
