import { useEffect, useRef, useState } from 'react'
import type { Clock } from './api'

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

export function formatClock(totalSeconds: number): string {
  const m = Math.floor(totalSeconds / 60)
  const s = totalSeconds % 60
  return `${m}:${String(s).padStart(2, '0')}`
}
