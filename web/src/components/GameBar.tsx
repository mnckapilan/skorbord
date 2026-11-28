import { ChevronLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Countdown } from '@/components/Countdown'
import { LiveStrip } from '@/components/LiveStrip'
import { CountUp } from '@/components/motion/CountUp'
import type { Clock } from '@/lib/api'
import type { Back } from '@/lib/back'
import { ordinal } from '@/lib/recap'
import { cn } from '@/lib/utils'

export type MyScore = { rank: number; points: number; color: string }

/**
 * Sticky top bar: back on the left, your team's score and the round timer on the right (any can
 * be missing), and the live-connection strip under them while updates are down.
 */
export function GameBar({
  gameId,
  back,
  clock,
  score,
}: {
  gameId: string
  back: Back | null
  clock: Clock | null
  score: MyScore | null
}) {
  return (
    <header className="sticky top-0 z-40 border-b-3 border-border bg-brand pt-[env(safe-area-inset-top)] text-brand-foreground">
      {(back || clock || score) && (
        <div className="mx-auto flex h-16 max-w-lg items-center gap-2 px-4">
          {back && (
            // The chip matches the timer; the link around it keeps a 56px tap target.
            <Link
              to={back.to}
              aria-label={`Back to ${back.label}`}
              className="group flex h-14 min-w-0 shrink items-center"
            >
              <span
                className={cn(
                  CHIP,
                  PRESS,
                  'min-w-0 gap-0.5 bg-background pr-3 pl-1.5 text-foreground',
                )}
              >
                <ChevronLeft aria-hidden strokeWidth={3} className="size-5 shrink-0" />
                <span className="truncate">{back.label}</span>
              </span>
            </Link>
          )}
          <div className="ml-auto flex shrink-0 items-center gap-2">
            {score && (
              <Link
                to={`/g/${gameId}/board`}
                aria-label={`Board: your team is ${ordinal(score.rank)} with ${score.points} points`}
                className="group flex h-14 items-center"
              >
                <span
                  className={cn(CHIP, PRESS, 'gap-1.5 px-2.5 text-main-foreground')}
                  style={{ backgroundColor: score.color }}
                >
                  <span>{ordinal(score.rank)}</span>
                  <span aria-hidden className="h-5 w-0.5 bg-border" />
                  <CountUp value={score.points} className="tabular-nums" />
                </span>
              </Link>
            )}
            {clock && (
              <Countdown
                key={clock.deadline}
                clock={clock}
                gameId={gameId}
                className={cn(CHIP, 'bg-main px-3 text-main-foreground')}
                urgentClassName="bg-urgent text-brand-foreground"
              />
            )}
          </div>
        </div>
      )}
      <LiveStrip />
    </header>
  )
}

/** Shared shape for the bar's chips: same height, border, radius and type. */
const CHIP =
  'inline-flex h-11 items-center rounded-base border-3 border-border text-lg leading-none font-heading transition-all'
const PRESS =
  'shadow-shadow group-active:translate-x-boxShadowX group-active:translate-y-boxShadowY group-active:shadow-none'
