import { Loader2Icon, WifiOffIcon } from 'lucide-react'
import { useLiveStatus } from '@/lib/live'

/** A strip under the top bar while live updates are down; empty (but announced) otherwise. */
export function LiveStrip() {
  const status = useLiveStatus()
  const offline = status === 'offline'
  const down = offline || status === 'reconnecting'
  return (
    <div role="status" aria-live="polite">
      {down && (
        <p className="mx-auto flex max-w-lg items-center gap-2 border-t-3 border-border bg-main px-4 py-2 text-base font-heading text-main-foreground">
          {offline ? (
            <WifiOffIcon aria-hidden strokeWidth={3} className="size-5 shrink-0" />
          ) : (
            <Loader2Icon
              aria-hidden
              strokeWidth={3}
              className="size-5 shrink-0 animate-spin"
            />
          )}
          {offline
            ? "You're offline. We'll catch up when you're back."
            : 'Reconnecting… scores may be a moment behind.'}
        </p>
      )}
    </div>
  )
}
