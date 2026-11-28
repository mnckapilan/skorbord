import { CloudOffIcon, TriangleAlertIcon } from 'lucide-react'
import { type Clock, NetworkError, sendError } from '@/lib/api'
import { formatClock, useSecondsLeft } from '@/lib/countdown'

/** From this many seconds left, a send that's stuck gets a warning. */
export const WARN_SECONDS = 120

/** Where the send stands, from a TanStack mutation. */
type Send = { isPaused: boolean; error: Error | null }

/**
 * What a player needs to know about a send that hasn't gone through: it's waiting for the
 * connection (it goes by itself when the phone is back online), or it failed (and whether we
 * know why). If it's stuck near the end of the round, a warning: answers count when they
 * reach the server, not when you tap send.
 */
export function SendStatus({
  send,
  what,
  round,
}: {
  send: Send
  /** What's being sent, in a sentence: "answer", "photo", "hint request". */
  what: string
  /** The round the send is for, to warn when time is nearly up. */
  round?: { gameId: string; clock: Clock }
}) {
  const stuck = send.isPaused || send.error instanceof NetworkError
  return (
    <>
      {send.isPaused && (
        <p role="status" className="flex items-start gap-2">
          <CloudOffIcon aria-hidden strokeWidth={3} className="mt-0.5 size-5 shrink-0" />
          No connection. Your {what} will send by itself when you're back online.
        </p>
      )}
      {send.error && <p role="alert">{sendError(send.error, what)}</p>}
      {stuck && round && <TimeWarning gameId={round.gameId} clock={round.clock} />}
    </>
  )
}

function TimeWarning({ gameId, clock }: { gameId: string; clock: Clock }) {
  const seconds = useSecondsLeft(gameId, clock)
  if (seconds === null || seconds > WARN_SECONDS) return null
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-base border-3 border-border bg-main p-3 font-heading text-main-foreground"
    >
      <TriangleAlertIcon aria-hidden strokeWidth={3} className="mt-0.5 size-5 shrink-0" />
      {seconds === 0
        ? "Time's up. If it hasn't reached us yet, it won't count."
        : `Only ${formatClock(seconds)} left. Find better signal: it only counts once it reaches us.`}
    </p>
  )
}
