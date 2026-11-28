import { type QueryClient, useQueryClient } from '@tanstack/react-query'
import { useEffect, useSyncExternalStore } from 'react'

/**
 * How the live connection is doing, as players should see it. `connecting` is the quiet first
 * attempt; `reconnecting` only shows after a drop lasts longer than `graceMs`, so a blip (or a
 * deploy) doesn't flash a banner.
 */
export type LiveStatus = 'connecting' | 'live' | 'reconnecting' | 'offline'

export const LIVE = {
  /** No `hello` this long after opening: the connect hung (common right after a Wi-Fi switch). */
  connectTimeoutMs: 10_000,
  /** The server pings every 15s; this much silence means the socket is dead but looks open. */
  idleTimeoutMs: 40_000,
  /** How long a drop may last before players are told about it. */
  graceMs: 3_000,
  backoffBaseMs: 1_000,
  backoffMaxMs: 30_000,
}

/**
 * A self-healing subscription to the server's `changed` pings. The server never sends data, so
 * catch-up is a full resync: `onSync` runs on every `hello` (each connect, so nothing that
 * happened while we were away, or between the first fetch and subscribing, is missed) and on
 * every `changed`.
 *
 * We own reconnection instead of trusting the browser's: on any error we close and retry with
 * exponential backoff and full jitter (so a deploy doesn't bring every phone back at once). A
 * watchdog catches dead sockets the browser hasn't noticed. Offline, we stop retrying and wait
 * for `online`; in the background, we close and reconnect when the screen is visible again.
 * Returns a function that tears it all down.
 */
export function connectLive(
  url: string,
  { onSync, onStatus }: { onSync: () => void; onStatus: (status: LiveStatus) => void },
): () => void {
  let source: EventSource | null = null
  let attempt = 0
  let status: LiveStatus = 'connecting'
  let watchdog: ReturnType<typeof setTimeout> | undefined
  let retry: ReturnType<typeof setTimeout> | undefined
  let grace: ReturnType<typeof setTimeout> | undefined

  const setStatus = (next: LiveStatus) => {
    if (next === status) return
    status = next
    onStatus(next)
  }
  const startGrace = () => {
    grace ??= setTimeout(() => setStatus('reconnecting'), LIVE.graceMs)
  }
  const stopGrace = () => {
    clearTimeout(grace)
    grace = undefined
  }
  const arm = (ms: number) => {
    clearTimeout(watchdog)
    watchdog = setTimeout(drop, ms)
  }

  function close() {
    source?.close()
    source = null
    clearTimeout(watchdog)
    clearTimeout(retry)
  }

  function open() {
    close()
    if (document.visibilityState === 'hidden') return
    if (!navigator.onLine) {
      stopGrace()
      setStatus('offline')
      return
    }
    const es = new EventSource(url)
    source = es
    const alive = () => arm(LIVE.idleTimeoutMs)
    es.addEventListener('hello', () => {
      attempt = 0
      stopGrace()
      setStatus('live')
      alive()
      onSync()
    })
    es.addEventListener('ping', alive)
    es.addEventListener('changed', () => {
      alive()
      onSync()
    })
    es.addEventListener('error', drop)
    arm(LIVE.connectTimeoutMs)
  }

  function drop() {
    close()
    if (!navigator.onLine) {
      stopGrace()
      setStatus('offline')
      return
    }
    startGrace()
    const ceiling = Math.min(LIVE.backoffMaxMs, LIVE.backoffBaseMs * 2 ** attempt)
    attempt += 1
    retry = setTimeout(open, ceiling * (0.5 + Math.random() / 2))
  }

  /** The network or the screen came back: try straight away, with a fresh backoff. */
  const resume = () => {
    attempt = 0
    if (status === 'offline') startGrace()
    open()
  }
  const onOffline = () => {
    close()
    stopGrace()
    setStatus('offline')
  }
  const onVisibility = () => {
    if (document.visibilityState === 'visible') {
      resume()
    } else {
      // Phones suspend background sockets anyway; close cleanly and resync on return.
      close()
      stopGrace()
    }
  }

  window.addEventListener('online', resume)
  window.addEventListener('offline', onOffline)
  document.addEventListener('visibilitychange', onVisibility)
  open()

  return () => {
    window.removeEventListener('online', resume)
    window.removeEventListener('offline', onOffline)
    document.removeEventListener('visibilitychange', onVisibility)
    close()
    stopGrace()
  }
}

let current: LiveStatus = 'connecting'
const listeners = new Set<() => void>()

function setLiveStatus(status: LiveStatus) {
  current = status
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** The live connection's status, for the "Reconnecting…" / "Offline" strip. */
export function useLiveStatus(): LiveStatus {
  return useSyncExternalStore(subscribe, () => current)
}

/** True when the live connection has been down long enough that players should know. */
export function useLiveDown(): boolean {
  const status = useLiveStatus()
  return status === 'reconnecting' || status === 'offline'
}

/**
 * Refetch everything after a ping. A query's first fetch can't be restarted (TanStack Query
 * joins the one in flight instead of cancelling it, as it does once there's data), so a ping
 * that lands while a screen is loading would be lost: that fetch may have read the server
 * before the change, and nothing refetches for `staleTime`. Fetch those again once they land.
 */
export async function resync(queryClient: QueryClient) {
  const loading = new Set(
    queryClient
      .getQueryCache()
      .findAll({ fetchStatus: 'fetching' })
      .filter((q) => q.state.data === undefined),
  )
  await queryClient.invalidateQueries()
  if (loading.size > 0)
    await queryClient.invalidateQueries({ predicate: (q) => loading.has(q) })
}

/** Keeps all queries fresh: mount once, at the app root. */
export function useLiveUpdates(url = '/api/events') {
  const queryClient = useQueryClient()

  useEffect(() => {
    const stop = connectLive(url, {
      onSync: () => void resync(queryClient),
      onStatus: setLiveStatus,
    })
    return () => {
      stop()
      setLiveStatus('connecting')
    }
  }, [queryClient, url])
}
