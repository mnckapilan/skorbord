import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import type { Clock } from '@/lib/api'
import { formatClock, useCountdown } from '@/lib/countdown'
import { gameQuery } from '@/lib/queries'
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
  // When this clock arrived; a cached clock shown later must not regain the elapsed time.
  const [mountedAt] = useState(() => Date.now())
  const receivedAt =
    queryClient.getQueryState(gameQuery(gameId).queryKey)?.dataUpdatedAt || mountedAt
  const seconds = useCountdown(clock, receivedAt, () => {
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
