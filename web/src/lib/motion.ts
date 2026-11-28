/** Buzz the phone, where the browser allows it (Android; iPhones ignore it). */
export function buzz(pattern: number | number[]) {
  if (typeof navigator !== 'undefined' && 'vibrate' in navigator)
    navigator.vibrate(pattern)
}

/** A quick head-shake, for an answer that didn't count. */
export const SHAKE = { x: [0, -12, 12, -8, 8, -4, 0] }

/** A repeatable "random" number in [0, 1) for piece `i`, so renders stay pure. */
export const jitter = (i: number, salt: number) => {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
  return x - Math.floor(x)
}
