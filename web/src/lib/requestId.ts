import { useMemo, useRef } from 'react'

/**
 * A random id for one send (a join, an answer, a photo). The server stores it with what was
 * sent, so sending the same thing again after a lost reply returns the stored one instead of a
 * duplicate (or "That name is already taken"). getRandomValues works on plain http too (a dev
 * server on the LAN), unlike randomUUID.
 */
export function newRequestId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

export const sameItems = <T>(a: readonly T[], b: readonly T[]) =>
  a.length === b.length && a.every((x, i) => x === b[i])

/**
 * One request id per thing being sent: sending the same value again (a retry after a failure,
 * or a paused send resuming) reuses its id; a different value gets a new one, and so does
 * anything sent after `done()` (call it once a send succeeded).
 */
export function useRequestIds<V>(same: (a: V, b: V) => boolean = Object.is) {
  const last = useRef<{ value: V; id: string } | null>(null)
  return useMemo(
    () => ({
      for(value: V): string {
        if (last.current === null || !same(last.current.value, value)) {
          last.current = { value, id: newRequestId() }
        }
        return last.current.id
      },
      done() {
        last.current = null
      },
    }),
    [same],
  )
}
