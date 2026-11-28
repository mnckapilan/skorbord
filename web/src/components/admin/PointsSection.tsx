import { useQuery } from '@tanstack/react-query'
import { Minus, Plus, Trash2 } from 'lucide-react'
import { useState, type SubmitEvent } from 'react'
import { TeamDot } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import {
  addAdjustment,
  deleteAdjustment,
  type AdminTeam,
  type Adjustment,
} from '@/lib/api'
import { adjustmentsQuery } from '@/lib/queries'
import { useAdminAction } from '@/lib/useAdminAction'
import { cn } from '@/lib/utils'

/** The most the host can give or take at once. Mirrors the backend. */
export const MAX_ADJUSTMENT = 500
/** Points are in tens; the picker moves in fives. */
const STEP = 5
const START = 10

const pts = (n: number) => `${n} ${n === 1 ? 'pt' : 'pts'}`

/**
 * Give or take points by hand, for anything the app got wrong (or did right but deserves
 * more). Everyone sees the reason in the results.
 */
export function PointsSection({
  gameId,
  token,
  teams,
}: {
  gameId: string
  token: string
  teams: AdminTeam[]
}) {
  const [teamId, setTeamId] = useState<string | null>(null)
  const [take, setTake] = useState(false)
  const [amount, setAmount] = useState(START)
  const [reason, setReason] = useState('')
  const list = useQuery(adjustmentsQuery(gameId, token))
  const add = useAdminAction(() =>
    addAdjustment(gameId, token, {
      team_id: teamId ?? '',
      points: take ? -amount : amount,
      reason: reason.trim(),
    }),
  )
  const team = teams.find((t) => t.id === teamId)
  const canSend = team !== undefined && reason.trim() !== '' && !add.isPending

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!canSend) return
    add.mutate(undefined, {
      onSuccess: () => {
        setReason('')
        setAmount(START)
      },
    })
  }

  if (teams.length === 0) return null
  return (
    <section aria-labelledby="points" className="space-y-3">
      <h2 id="points" className="text-xl">
        Points
      </h2>
      <p className="text-sm">
        Fix a mistake or reward something special. Everyone sees the reason in the
        results.
      </p>
      <Card>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <fieldset className="space-y-2">
              <legend className="font-heading">Team</legend>
              <div className="grid grid-cols-2 gap-2">
                {teams.map((t) => (
                  <Toggle
                    key={t.id}
                    pressed={t.id === teamId}
                    onClick={() => setTeamId(t.id)}
                  >
                    <TeamDot color={t.color} />
                    <span className="truncate">{t.name}</span>
                  </Toggle>
                ))}
              </div>
            </fieldset>
            <fieldset className="space-y-2">
              <legend className="font-heading">Points</legend>
              <div className="grid grid-cols-2 gap-2">
                <Toggle pressed={!take} onClick={() => setTake(false)}>
                  <Plus aria-hidden="true" className="size-4" /> Give
                </Toggle>
                <Toggle pressed={take} onClick={() => setTake(true)}>
                  <Minus aria-hidden="true" className="size-4" /> Take
                </Toggle>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="neutral"
                  size="icon-lg"
                  aria-label={`${STEP} fewer`}
                  disabled={amount <= STEP}
                  onClick={() => setAmount((n) => Math.max(STEP, n - STEP))}
                >
                  <Minus aria-hidden="true" />
                </Button>
                <span
                  data-testid="amount"
                  className="flex h-14 flex-1 items-center justify-center rounded-base border-3 border-border bg-secondary-background text-2xl font-heading tabular-nums"
                >
                  {amount}
                </span>
                <Button
                  type="button"
                  variant="neutral"
                  size="icon-lg"
                  aria-label={`${STEP} more`}
                  disabled={amount >= MAX_ADJUSTMENT}
                  onClick={() => setAmount((n) => Math.min(MAX_ADJUSTMENT, n + STEP))}
                >
                  <Plus aria-hidden="true" />
                </Button>
              </div>
            </fieldset>
            <div className="space-y-2">
              <label htmlFor="adjust-reason" className="block font-heading">
                Reason
              </label>
              <Input
                id="adjust-reason"
                value={reason}
                maxLength={80}
                autoComplete="off"
                placeholder="Best team selfie"
                onChange={(e) => setReason(e.target.value)}
              />
            </div>
            <Button
              type="submit"
              variant="neutral"
              className="w-full"
              disabled={!canSend}
            >
              {team
                ? take
                  ? `Take ${pts(amount)} from ${team.name}`
                  : `Give ${pts(amount)} to ${team.name}`
                : 'Pick a team'}
            </Button>
          </form>
        </CardContent>
      </Card>
      {list.error && <p role="alert">{list.error.message}</p>}
      {list.data && list.data.length > 0 && (
        <ul aria-label="Points given and taken" className="space-y-2">
          {[...list.data].reverse().map((a) => (
            <AdjustmentRow
              key={a.id}
              adjustment={a}
              team={teams.find((t) => t.id === a.team_id)}
              gameId={gameId}
              token={token}
            />
          ))}
        </ul>
      )}
    </section>
  )
}

function AdjustmentRow({
  adjustment,
  team,
  gameId,
  token,
}: {
  adjustment: Adjustment
  team: AdminTeam | undefined
  gameId: string
  token: string
}) {
  const remove = useAdminAction(() => deleteAdjustment(gameId, token, adjustment.id))
  const { points, reason } = adjustment
  const name = team?.name ?? 'A team'
  return (
    <li className="flex items-center gap-3 rounded-base border-3 border-border bg-secondary-background py-1 pr-1 pl-3">
      <Badge className={cn('text-sm', points > 0 ? 'bg-green-300' : 'bg-red-200')}>
        {points > 0 ? `+${points}` : `−${-points}`}
      </Badge>
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5 font-heading">
          {team && <TeamDot color={team.color} />}
          {name}
        </span>
        <span className="block text-sm break-words">{reason}</span>
      </span>
      <Button
        variant="neutral"
        size="icon-lg"
        aria-label={`Undo ${points > 0 ? '+' : '−'}${Math.abs(points)} for ${name}: ${reason}`}
        disabled={remove.isPending}
        onClick={() => remove.mutate()}
      >
        <Trash2 aria-hidden="true" />
      </Button>
    </li>
  )
}

function Toggle({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        'flex h-14 min-w-0 items-center justify-center gap-2 rounded-base border-3 border-border px-3 font-heading active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
        pressed ? 'bg-main shadow-none' : 'bg-secondary-background shadow-shadow',
      )}
    >
      {children}
    </button>
  )
}
