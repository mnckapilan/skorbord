import { ChevronLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Countdown } from '@/components/Countdown'
import { LiveStrip } from '@/components/LiveStrip'
import type { Clock } from '@/lib/api'
import type { Back } from '@/lib/back'
import { cn } from '@/lib/utils'

/**
 * Sticky top bar: back on the left, the round timer on the right (either can be missing), and
 * the live-connection strip under them while updates are down.
 */
export function GameBar({
  gameId,
  back,
  clock,
}: {
  gameId: string
  back: Back | null
  clock: Clock | null
}) {
  return (
    <header className="sticky top-0 z-40 border-b-3 border-border bg-secondary-background pt-[env(safe-area-inset-top)]">
      {(back || clock) && (
        <div className="mx-auto flex h-16 max-w-lg items-center gap-3 px-4">
          {back && (
            // The chip matches the timer; the link around it keeps a 56px tap target.
            <Link
              to={back.to}
              aria-label={`Back to ${back.label}`}
              className="group flex h-14 max-w-[45%] shrink-0 items-center"
            >
              <span
                className={cn(
                  CHIP,
                  'min-w-0 gap-0.5 bg-background pr-3 pl-1.5 shadow-shadow group-active:translate-x-boxShadowX group-active:translate-y-boxShadowY group-active:shadow-none',
                )}
              >
                <ChevronLeft aria-hidden strokeWidth={3} className="size-5 shrink-0" />
                <span className="truncate">{back.label}</span>
              </span>
            </Link>
          )}
          {clock && (
            <Countdown
              key={clock.deadline}
              clock={clock}
              gameId={gameId}
              className={cn(CHIP, 'ml-auto shrink-0 bg-main px-3 text-main-foreground')}
            />
          )}
        </div>
      )}
      <LiveStrip />
    </header>
  )
}

/** Shared shape for the bar's chips: same height, border, radius and type. */
const CHIP =
  'inline-flex h-11 items-center rounded-base border-3 border-border text-lg leading-none font-heading transition-all'
