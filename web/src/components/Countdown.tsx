import { useQueryClient } from '@tanstack/react-query'
import { m } from 'motion/react'
import type { Clock } from '@/lib/api'
import { formatClock, useSecondsLeft } from '@/lib/countdown'
import { cn } from '@/lib/utils'

/** The last minute turns the timer red; the last ten seconds each land with a thump. */
export const URGENT_SECONDS = 60
const FINAL_SECONDS = 10

export function Countdown({
  clock,
  gameId,
  className,
  urgentClassName = 'text-urgent',
}: {
  clock: Clock
  gameId: string
  className?: string
  urgentClassName?: string
}) {
  const queryClient = useQueryClient()
  const seconds = useSecondsLeft(gameId, clock, () => {
    // Time's up: the clock, and results revealed at the end, change.
    void queryClient.invalidateQueries()
  })
  if (seconds === null) return null
  const urgent = seconds <= URGENT_SECONDS
  const final = seconds > 0 && seconds <= FINAL_SECONDS
  return (
    <p
      role="timer"
      aria-label="Time left"
      data-urgent={urgent || undefined}
      className={cn(
        'text-6xl font-heading tabular-nums',
        className,
        urgent && urgentClassName,
        urgent && !final && 'motion-safe:animate-pulse',
      )}
    >
      {final ? (
        <m.span
          key={seconds}
          className="inline-block"
          initial={{ scale: 1.35 }}
          animate={{ scale: 1 }}
          transition={{ type: 'spring', stiffness: 600, damping: 20 }}
        >
          {formatClock(seconds)}
        </m.span>
      ) : (
        formatClock(seconds)
      )}
    </p>
  )
}
