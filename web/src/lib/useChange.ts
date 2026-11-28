import { useState } from 'react'

type Change<T> = { seen: { value: T } | null; count: number; from: T | undefined; to: T }

/**
 * Counts the times `value` changed while this screen watched it (the first value it sees, once
 * `ready`, isn't a change). Use the count as a `key` to replay an animation.
 */
export function useChange<T>(value: T, ready = true) {
  const [change, setChange] = useState<Change<T>>({
    seen: null,
    count: 0,
    from: undefined,
    to: value,
  })
  // Adjusting state while rendering (not in an effect): React re-renders straight away.
  if (ready && (change.seen === null || !Object.is(change.seen.value, value))) {
    setChange(
      change.seen === null
        ? { ...change, seen: { value }, to: value }
        : {
            seen: { value },
            count: change.count + 1,
            from: change.seen.value,
            to: value,
          },
    )
  }
  return change
}
