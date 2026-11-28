import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import type { Clock } from '@/lib/api'
import { formatClock, useCountdown } from '@/lib/countdown'
import { gameQuery } from '@/lib/queries'

export function Countdown({ clock, gameId }: { clock: Clock; gameId: string }) {
  const queryClient = useQueryClient()
  // When this clock arrived; a cached clock shown later must not regain the elapsed time.
  const [mountedAt] = useState(() => Date.now())
  const receivedAt =
    queryClient.getQueryState(gameQuery(gameId).queryKey)?.dataUpdatedAt || mountedAt
  const seconds = useCountdown(clock, receivedAt, () => {
    void queryClient.invalidateQueries({ queryKey: ['game', gameId] })
  })
  if (seconds === null) return null
  return (
    <p role="timer" aria-label="Time left" className="text-6xl font-heading tabular-nums">
      {formatClock(seconds)}
    </p>
  )
}
