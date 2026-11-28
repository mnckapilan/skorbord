import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { joinGame } from '@/lib/api'
import { joinInfoQuery } from '@/lib/queries'
import { useRequestIds } from '@/lib/requestId'
import { getSession, setSession } from '@/lib/session'

export function Join() {
  const { invite = '' } = useParams()
  const navigate = useNavigate()
  const info = useQuery(joinInfoQuery(invite))
  const [name, setName] = useState('')
  // Tapping Join again after a lost reply is the same join, not a second player.
  const ids = useRequestIds<string>()
  const join = useMutation({
    mutationFn: (v: { name: string; requestId: string }) =>
      joinGame(invite, v.name, v.requestId),
    onSuccess: (s) => {
      ids.done()
      setSession({
        token: s.token,
        gameId: s.game_id,
        playerId: s.player_id,
        teamId: s.team_id,
      })
      void navigate(`/g/${s.game_id}`)
    },
  })

  if (info.isPending) return <Screen title="Loading…" />
  if (info.error) {
    return <ErrorScreen title="Link problem" message={info.error.message} />
  }

  const { game_id, game_title, team } = info.data
  const existing = getSession()?.gameId === game_id

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    const trimmed = name.trim()
    join.mutate({ name: trimmed, requestId: ids.for(trimmed) })
  }

  return (
    <Screen title={`Join ${team.name}`}>
      <Card style={{ backgroundColor: team.color }}>
        <CardContent className="text-lg font-heading">
          {team.name} in {game_title}
        </CardContent>
      </Card>
      {existing ? (
        <>
          <p>You already joined this game on this phone.</p>
          <StickyBar>
            <Link
              to={`/g/${game_id}`}
              className={buttonVariants({ size: 'xl', className: 'w-full' })}
            >
              Continue
            </Link>
          </StickyBar>
        </>
      ) : (
        <>
          <form id="join-form" onSubmit={submit} className="space-y-2">
            <label htmlFor="name" className="text-lg font-heading">
              Your name
            </label>
            <Input
              id="name"
              value={name}
              maxLength={30}
              autoComplete="given-name"
              onChange={(e) => setName(e.target.value)}
            />
          </form>
          {join.error && <p role="alert">{join.error.message}</p>}
          <StickyBar>
            <Button
              type="submit"
              form="join-form"
              size="xl"
              className="w-full"
              disabled={join.isPending || name.trim() === ''}
            >
              Join
            </Button>
          </StickyBar>
        </>
      )}
    </Screen>
  )
}
