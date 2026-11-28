import { useMutation, useQuery } from '@tanstack/react-query'
import { m, useReducedMotion } from 'motion/react'
import { useState, type SubmitEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { BackHome } from '@/components/BackHome'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { joinGame } from '@/lib/api'
import { isNotFound, joinErrorMessage } from '@/lib/invite'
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
  const reduce = useReducedMotion()
  const [welcome, setWelcome] = useState<string | null>(null)
  const join = useMutation({
    mutationFn: (v: { name: string; requestId: string }) =>
      joinGame(invite, v.name, v.requestId),
    onSuccess: (s, v) => {
      ids.done()
      setSession({
        token: s.token,
        gameId: s.game_id,
        playerId: s.player_id,
        teamId: s.team_id,
      })
      // Your team's colour sweeps up and your name card drops in, then you're in the game.
      if (reduce) {
        void navigate(`/g/${s.game_id}`)
        return
      }
      setWelcome(v.name)
      setTimeout(() => void navigate(`/g/${s.game_id}`), WELCOME_MS)
    },
  })

  if (info.isPending) return <Screen title="Loading…" />
  if (info.error) {
    return (
      <Screen
        title={isNotFound(info.error) ? 'Code not recognised' : 'Link problem'}
        aside={<BackHome />}
      >
        <p role="alert">{joinErrorMessage(info.error)}</p>
        <Link to="/join" className={buttonVariants({ size: 'xl', className: 'w-full' })}>
          Type the code
        </Link>
      </Screen>
    )
  }

  const { game_id, game_title, team } = info.data
  const existing = getSession()?.gameId === game_id

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    const trimmed = name.trim()
    join.mutate({ name: trimmed, requestId: ids.for(trimmed) })
  }

  if (join.isSuccess && welcome !== null) {
    return (
      <m.div
        role="status"
        className="fixed inset-0 z-50 flex items-center justify-center px-6"
        style={{ backgroundColor: team.color }}
        initial={{ clipPath: 'inset(100% 0 0 0)' }}
        animate={{ clipPath: 'inset(0% 0 0 0)' }}
        transition={{ duration: 0.45, ease: 'easeOut' }}
      >
        <m.div
          className="w-full max-w-sm rounded-base border-3 border-border bg-secondary-background p-6 text-center shadow-shadow"
          initial={{ y: -300, rotate: -10 }}
          animate={{ y: 0, rotate: -2 }}
          transition={{ type: 'spring', stiffness: 300, damping: 16, delay: 0.3 }}
        >
          <p className="text-sm tracking-widest uppercase">Welcome to {team.name}</p>
          <p className="text-4xl font-heading break-words">{welcome}</p>
        </m.div>
      </m.div>
    )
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

const WELCOME_MS = 1300
