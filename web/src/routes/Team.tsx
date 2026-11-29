import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useEffect, useState, type SubmitEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { SendStatus } from '@/components/SendStatus'
import { StickyBar } from '@/components/StickyBar'
import { TeamCard } from '@/components/TeamCard'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { toast } from '@/components/ui/toast'
import { ApiError, pickTeam, startTeam, type GameView, type TeamView } from '@/lib/api'
import { teamOf } from '@/lib/myTeam'
import { gameQuery, meQuery } from '@/lib/queries'
import { clearSession, getSession } from '@/lib/session'
import { copyLink, joinUrl } from '@/lib/share'
import { cn } from '@/lib/utils'

/** What you've tapped: a team to join, or a new one to start. */
type Choice = { team: TeamView } | { name: string }

/**
 * Your team, and the place to pick one: players organise themselves. Tap a team (or "New
 * team"), then join or start it from the bar. Teams lock while a round runs, except for a
 * player who has none yet.
 */
export function Team() {
  const { gameId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const me = useQuery({ ...meQuery(mine?.token ?? ''), enabled: mine !== null })
  const game = useQuery(gameQuery(gameId))
  const teamId = mine ? teamOf(game.data, mine.playerId) : null
  const [choice, setChoice] = useState<Choice | null>(null)
  const send = useMutation({
    mutationFn: (c: Choice) =>
      'team' in c
        ? pickTeam(mine?.token ?? '', c.team.id)
        : startTeam(mine?.token ?? '', c.name.trim()),
    onSuccess: async (data, c) => {
      const first = teamId === null
      setChoice(null)
      queryClient.setQueryData(meQuery(mine?.token ?? '').queryKey, data)
      await queryClient.invalidateQueries({ queryKey: gameQuery(gameId).queryKey })
      const name = 'team' in c ? c.team.name : c.name.trim()
      toast.add({
        title: first ? `You're in ${name}` : `Switched to ${name}`,
        type: 'success',
      })
      // Your first team: off to play. A switch: stay and see your new team.
      if (first) void navigate(`/g/${gameId}`)
    },
  })

  const kicked = me.error instanceof ApiError && me.error.status === 401
  useEffect(() => {
    if (kicked) clearSession()
  }, [kicked])

  if (!mine) {
    return (
      <Screen title="Team">
        <p>
          You haven&apos;t joined this game on this phone. Ask your host for its code.
        </p>
        <Link to="/join" className={buttonVariants({ size: 'xl', className: 'w-full' })}>
          Join with a code
        </Link>
      </Screen>
    )
  }
  if (kicked) {
    return <ErrorScreen title="Team" message="You were removed from this game." />
  }
  if (me.error ?? game.error) {
    return <ErrorScreen title="Team" message={(me.error ?? game.error)!.message} />
  }
  if (!game.data || !me.data) return <Screen title="Team" />

  const team = game.data.teams.find((t) => t.id === teamId)
  const others = game.data.teams.filter((t) => t.id !== teamId)
  const canChange = me.data.can_change_team
  const playing = game.data.clock.phase === 'playing'

  return (
    <Screen title={team ? team.name : 'Pick a team'}>
      <p className="text-lg">Playing as {me.data.name}</p>
      {team && <TeamCard team={team} />}
      {!team && playing && (
        <Card className="bg-main">
          <CardContent className="font-heading">
            A round is on. Pick a team to start answering.
          </CardContent>
        </Card>
      )}

      {canChange && (
        <section className="space-y-3" aria-labelledby="pick-heading">
          <h2 id="pick-heading" className="text-xl">
            {team ? 'Switch team' : 'Join a team'}
          </h2>
          {others.length === 0 && !team && <p>No teams yet. Start the first one!</p>}
          {others.map((t) => (
            <TeamOption
              key={t.id}
              team={t}
              picked={choice !== null && 'team' in choice && choice.team.id === t.id}
              onPick={() => setChoice({ team: t })}
            />
          ))}
          <NewTeamOption
            choice={choice}
            onPick={() => setChoice({ name: '' })}
            onName={(name) => setChoice({ name })}
            onSubmit={() => choice && send.mutate(choice)}
          />
        </section>
      )}
      {!canChange && team && playing && (
        <p>Teams are locked while a round is on. You can switch in the break.</p>
      )}

      <Unassigned game={game.data} />
      <InviteCard code={me.data.join_code} />
      <Link
        to="/"
        className={buttonVariants({ variant: 'neutral', className: 'w-full' })}
      >
        Play a different game
      </Link>

      {canChange && (
        <StickyBar>
          <SendStatus send={send} what="team change" />
          <Button
            size="xl"
            className="w-full"
            disabled={!ready(choice) || send.isPending}
            onClick={() => choice && send.mutate(choice)}
          >
            {label(choice, team !== undefined)}
          </Button>
        </StickyBar>
      )}
    </Screen>
  )
}

const ready = (c: Choice | null) => c !== null && ('team' in c || c.name.trim() !== '')

function label(c: Choice | null, hasTeam: boolean): string {
  if (c === null) return hasTeam ? 'Pick a team to switch' : 'Pick a team'
  if ('team' in c) return `${hasTeam ? 'Switch to' : 'Join'} ${c.team.name}`
  return c.name.trim() ? `Start ${c.name.trim()}` : 'Name your team'
}

function TeamOption({
  team,
  picked,
  onPick,
}: {
  team: TeamView
  picked: boolean
  onPick: () => void
}) {
  const names = team.players.map((p) => p.name).join(', ')
  return (
    <button
      type="button"
      aria-pressed={picked}
      onClick={onPick}
      className={cn(
        'flex min-h-16 w-full items-stretch overflow-hidden rounded-base border-3 border-border text-left shadow-shadow transition-all active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
        picked ? 'bg-main' : 'bg-secondary-background',
      )}
    >
      <span
        aria-hidden
        className="w-6 shrink-0"
        style={{ backgroundColor: team.color }}
      />
      <span className="flex min-w-0 flex-col justify-center px-4 py-2">
        <span className="text-xl font-heading">{team.name}</span>
        <span className="truncate text-sm">
          {team.players.length === 0 ? 'Nobody yet' : names}
        </span>
      </span>
    </button>
  )
}

function NewTeamOption({
  choice,
  onPick,
  onName,
  onSubmit,
}: {
  choice: Choice | null
  onPick: () => void
  onName: (name: string) => void
  onSubmit: () => void
}) {
  const open = choice !== null && 'name' in choice
  if (!open) {
    return (
      <Button variant="neutral" size="xl" className="w-full" onClick={onPick}>
        <Plus aria-hidden strokeWidth={3} /> New team
      </Button>
    )
  }
  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (choice.name.trim()) onSubmit()
  }
  return (
    <form
      onSubmit={submit}
      className="space-y-2 rounded-base border-3 border-border bg-main p-4 shadow-shadow"
    >
      <label htmlFor="team-name" className="block text-lg font-heading">
        New team name
      </label>
      <Input
        id="team-name"
        value={choice.name}
        maxLength={40}
        enterKeyHint="go"
        placeholder="e.g. The Meatballs"
        onChange={(e) => onName(e.target.value)}
      />
    </form>
  )
}

function Unassigned({ game }: { game: GameView }) {
  if (game.unassigned.length === 0) return null
  return (
    <p>
      <span className="font-heading">Still picking a team: </span>
      {game.unassigned.map((p) => p.name).join(', ')}
    </p>
  )
}

/** The game's code, to bring friends in. */
function InviteCard({ code }: { code: string }) {
  return (
    <Card className="bg-brand text-brand-foreground">
      <CardContent className="space-y-3">
        <p className="font-heading">Bring friends: the game code is</p>
        <p className="text-center font-mono text-4xl font-heading tracking-[0.3em]">
          {code}
        </p>
        <Button
          variant="neutral"
          className="w-full"
          onClick={() => void copyLink(joinUrl(code), 'Join link')}
        >
          Copy join link
        </Button>
      </CardContent>
    </Card>
  )
}
