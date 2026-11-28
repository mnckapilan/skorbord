import { Crown } from 'lucide-react'
import { m } from 'motion/react'
import { useEffect, useState } from 'react'
import { Confetti } from '@/components/motion/Confetti'
import { TeamDot } from '@/components/TeamChips'
import { Card, CardContent } from '@/components/ui/card'
import type { TeamScore } from '@/lib/api'
import { ordinal, winnerHeadline } from '@/lib/recap'
import { cn } from '@/lib/utils'

const HEIGHT: Record<number, string> = { 1: 'h-36', 2: 'h-24', 3: 'h-16' }
// Blocks rise third, second, then first; the confetti goes when the winner's block lands.
const RISE_DELAY: Record<number, number> = { 1: 1.1, 2: 0.6, 3: 0.2 }
const RISE_S = 0.5
const pts = (n: number) => `${n} ${Math.abs(n) === 1 ? 'pt' : 'pts'}`

/** The top three on blocks (2nd, 1st, 3rd), ties at the same height, then everyone else. */
export function Podium({
  teams,
  myTeamId,
}: {
  teams: TeamScore[]
  myTeamId: string | null
}) {
  const top = teams.slice(0, 3)
  const order = [top[1], top[0], top[2]].filter((t): t is TeamScore => t !== undefined)
  const rest = teams.slice(3)
  const [landed, setLanded] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setLanded(true), (RISE_DELAY[1]! + RISE_S) * 1000)
    return () => clearTimeout(t)
  }, [])
  const winnerColor = teams.find((t) => t.rank === 1)?.color
  return (
    <section aria-label="Final standings" className="space-y-4">
      {landed && <Confetti color={winnerColor} />}
      <Card className="relative overflow-hidden bg-main">
        <Sparkle className="top-3 left-4 rotate-12" />
        <Sparkle className="top-10 right-6 -rotate-12" />
        <CardContent className="space-y-5">
          <p className="text-center text-sm tracking-widest uppercase">Game over</p>
          <h2 className="text-center text-3xl leading-tight">{winnerHeadline(teams)}</h2>
          <ol className="flex items-end justify-center gap-2">
            {order.map((t) => {
              const mine = t.team_id === myTeamId
              const delay = RISE_DELAY[t.rank] ?? 0.2
              return (
                <li
                  key={t.team_id}
                  aria-label={`${ordinal(t.rank)}: ${t.name}, ${pts(t.points)}`}
                  aria-current={mine ? 'true' : undefined}
                  className="flex w-1/3 max-w-32 flex-col items-center gap-1"
                >
                  <m.span
                    className="flex w-full flex-col items-center gap-1"
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: delay + RISE_S * 0.6 }}
                  >
                    {t.rank === 1 && (
                      <Crown
                        aria-hidden="true"
                        className="size-8 fill-white motion-safe:animate-bounce"
                      />
                    )}
                    <span className="w-full truncate text-center font-heading">
                      {t.name}
                    </span>
                    {mine && (
                      <span className="rounded-base border-2 border-border bg-secondary-background px-1.5 text-xs">
                        You
                      </span>
                    )}
                    <span className="text-sm font-heading tabular-nums">
                      {pts(t.points)}
                    </span>
                  </m.span>
                  <m.span
                    initial={{ scaleY: 0 }}
                    animate={{ scaleY: 1 }}
                    transition={{ delay, duration: RISE_S, type: 'spring', bounce: 0.35 }}
                    className={cn(
                      'origin-bottom',
                      'flex w-full items-start justify-center rounded-t-base border-3 border-b-0 border-border pt-2 shadow-shadow',
                      HEIGHT[t.rank] ?? 'h-12',
                    )}
                    style={{ backgroundColor: t.color }}
                  >
                    <span className="rounded-base border-3 border-border bg-secondary-background px-2 text-3xl font-heading tabular-nums">
                      {t.rank}
                    </span>
                  </m.span>
                </li>
              )
            })}
          </ol>
        </CardContent>
      </Card>
      {rest.length > 0 && (
        <ol className="space-y-2">
          {rest.map((t) => (
            <li
              key={t.team_id}
              aria-current={t.team_id === myTeamId ? 'true' : undefined}
              className="flex items-center gap-3 rounded-base border-3 border-border bg-secondary-background px-4 py-3"
            >
              <span className="w-6 text-xl font-heading tabular-nums">{t.rank}</span>
              <TeamDot color={t.color} />
              <span className="flex-1 font-heading">{t.name}</span>
              <span className="font-heading tabular-nums">{pts(t.points)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function Sparkle({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'pointer-events-none absolute size-4 border-3 border-border bg-secondary-background motion-safe:animate-pulse',
        className,
      )}
    />
  )
}
