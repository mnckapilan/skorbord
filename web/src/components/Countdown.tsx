import { useQueryClient } from '@tanstack/react-query'
import type { Clock } from '@/lib/api'
import { formatClock, useSecondsLeft } from '@/lib/countdown'
import { cn } from '@/lib/utils'

export function Countdown({
  clock,
  gameId,
  className,
}: {
  clock: Clock
  gameId: string
  className?: string
}) {
  const queryClient = useQueryClient()
  const seconds = useSecondsLeft(gameId, clock, () => {
    // Time's up: the clock, and results revealed at the end, change.
    void queryClient.invalidateQueries()
  })
  if (seconds === null) return null
  return (
    <p
      role="timer"
      aria-label="Time left"
      className={cn('text-6xl font-heading tabular-nums', className)}
    >
      {formatClock(seconds)}
    </p>
  )
}
