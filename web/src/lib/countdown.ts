import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import type { Clock } from './api'
import { gameQuery } from './queries'

/**
 * Seconds left until `clock.deadline`, corrected for the phone's clock skew: `server_now` was
 * true at `receivedAt` (our clock, ms), so the server's time now is
 * `server_now + (Date.now() - receivedAt)`. Ticks every second and calls `onExpire` once at 0.
 */
export function useCountdown(
  clock: Clock,
  receivedAt: number,
  onExpire: () => void,
): number | null {
  const { deadline, server_now } = clock
  const [now, setNow] = useState(() => Date.now())
  const expire = useRef(onExpire)
  useEffect(() => {
    expire.current = onExpire
  })

  useEffect(() => {
    if (deadline === null) return
    let fired = false
    const tick = () => {
      const t = Date.now()
      setNow(t)
      if (!fired && remainingMs(deadline, server_now, receivedAt, t) <= 0) {
        fired = true
        expire.current()
      }
    }
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [deadline, server_now, receivedAt])

  if (deadline === null) return null
  return Math.max(0, Math.ceil(remainingMs(deadline, server_now, receivedAt, now) / 1000))
}

function remainingMs(
  deadline: string,
  serverNow: string,
  receivedAt: number,
  now: number,
) {
  return Date.parse(deadline) - Date.parse(serverNow) - (now - receivedAt)
}

/**
 * Seconds left in the game's running round (null outside one), timed from when the game's
 * clock was fetched: a cached clock shown later must not regain the time that passed.
 */
export function useSecondsLeft(
  gameId: string,
  clock: Clock,
  onExpire: () => void = () => {},
): number | null {
  const queryClient = useQueryClient()
  const [mountedAt] = useState(() => Date.now())
  const receivedAt =
    queryClient.getQueryState(gameQuery(gameId).queryKey)?.dataUpdatedAt || mountedAt
  return useCountdown(clock, receivedAt, onExpire)
}

export function formatClock(totalSeconds: number): string {
  const m = Math.floor(totalSeconds / 60)
  const s = totalSeconds % 60
  return `${m}:${String(s).padStart(2, '0')}`
}
