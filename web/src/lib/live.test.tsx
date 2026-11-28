import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query'
import { act, render, renderHook, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LiveStrip } from '@/components/LiveStrip'
import { LIVE, resync, useLiveStatus, useLiveUpdates } from './live'

class MockEventSource {
  static instances: MockEventSource[] = []
  listeners: Record<string, (() => void)[]> = {}
  closed = false
  constructor(public url: string) {
    MockEventSource.instances.push(this)
  }
  addEventListener(type: string, fn: () => void) {
    ;(this.listeners[type] ??= []).push(fn)
  }
  emit(type: string) {
    if (!this.closed) this.listeners[type]?.forEach((fn) => fn())
  }
  close() {
    this.closed = true
  }
}

const sources = () => MockEventSource.instances
const latest = () => sources().at(-1)!
let online = true
let visibility: DocumentVisibilityState = 'visible'

function setup() {
  const queryClient = new QueryClient()
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const hook = renderHook(
    () => {
      useLiveUpdates()
      return useLiveStatus()
    },
    { wrapper },
  )
  return { invalidate, ...hook }
}

function step(fn: () => void) {
  act(fn)
}

function goOffline() {
  online = false
  step(() => window.dispatchEvent(new Event('offline')))
}

function goOnline() {
  online = true
  step(() => window.dispatchEvent(new Event('online')))
}

function setVisibility(next: DocumentVisibilityState) {
  visibility = next
  step(() => document.dispatchEvent(new Event('visibilitychange')))
}

beforeEach(() => {
  vi.useFakeTimers()
  MockEventSource.instances = []
  online = true
  visibility = 'visible'
  vi.stubGlobal('EventSource', MockEventSource)
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => online)
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility)
  vi.spyOn(Math, 'random').mockReturnValue(1) // no jitter: delays are the backoff ceiling
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

it('opens one stream and resyncs on every hello and changed', () => {
  const { invalidate, result } = setup()
  expect(sources()).toHaveLength(1)
  expect(latest().url).toBe('/api/events')
  expect(result.current).toBe('connecting')

  step(() => latest().emit('hello'))
  expect(result.current).toBe('live')
  expect(invalidate).toHaveBeenCalledTimes(1) // catches anything between first fetch and subscribe

  step(() => latest().emit('changed'))
  expect(invalidate).toHaveBeenCalledTimes(2)
})

it('reconnects with exponential backoff and resyncs once back', () => {
  const { invalidate, result } = setup()
  step(() => latest().emit('hello'))

  step(() => latest().emit('error'))
  expect(sources()[0]!.closed).toBe(true)
  step(() => vi.advanceTimersByTime(LIVE.backoffBaseMs - 1))
  expect(sources()).toHaveLength(1)
  step(() => vi.advanceTimersByTime(1))
  expect(sources()).toHaveLength(2)

  step(() => latest().emit('error'))
  step(() => vi.advanceTimersByTime(LIVE.backoffBaseMs * 2 - 1))
  expect(sources()).toHaveLength(2)
  step(() => vi.advanceTimersByTime(1))
  expect(sources()).toHaveLength(3)

  step(() => latest().emit('hello'))
  expect(result.current).toBe('live')
  expect(invalidate).toHaveBeenCalledTimes(2)

  // A good connection resets the backoff.
  step(() => latest().emit('error'))
  step(() => vi.advanceTimersByTime(LIVE.backoffBaseMs))
  expect(sources()).toHaveLength(4)
})

it('caps the backoff and jitters it', () => {
  vi.mocked(Math.random).mockReturnValue(0) // the shortest jittered delay: half the ceiling
  vi.spyOn(LIVE, 'connectTimeoutMs', 'get').mockReturnValue(1_000_000) // only errors here
  setup()
  const delays = [500, 1_000, 2_000, 4_000, 8_000, 15_000, 15_000]
  delays.forEach((delay, i) => {
    step(() => latest().emit('error'))
    step(() => vi.advanceTimersByTime(delay - 1))
    expect(sources()).toHaveLength(i + 1)
    step(() => vi.advanceTimersByTime(1))
    expect(sources()).toHaveLength(i + 2)
  })
})

it('only says reconnecting once a drop outlasts the grace period', () => {
  const { result } = setup()
  step(() => latest().emit('hello'))
  step(() => latest().emit('error'))
  step(() => vi.advanceTimersByTime(LIVE.graceMs - 1))
  expect(result.current).toBe('live')
  step(() => vi.advanceTimersByTime(1))
  expect(result.current).toBe('reconnecting')
})

it('drops a socket that goes silent, and one whose connect hangs', () => {
  setup()
  step(() => vi.advanceTimersByTime(LIVE.connectTimeoutMs))
  expect(sources()[0]!.closed).toBe(true)
  step(() => vi.advanceTimersByTime(LIVE.backoffBaseMs))
  expect(sources()).toHaveLength(2)

  step(() => latest().emit('hello'))
  for (let i = 0; i < 5; i++) {
    step(() => vi.advanceTimersByTime(LIVE.idleTimeoutMs - 1))
    step(() => latest().emit('ping')) // pings keep it alive
  }
  expect(latest().closed).toBe(false)
  step(() => vi.advanceTimersByTime(LIVE.idleTimeoutMs))
  expect(latest().closed).toBe(true)
})

it('waits out being offline, then reconnects straight away', () => {
  const { invalidate, result } = setup()
  step(() => latest().emit('hello'))

  goOffline()
  expect(result.current).toBe('offline')
  expect(latest().closed).toBe(true)
  step(() => vi.advanceTimersByTime(60_000))
  expect(sources()).toHaveLength(1) // no retries while offline

  goOnline()
  expect(sources()).toHaveLength(2)
  expect(result.current).toBe('offline')
  step(() => latest().emit('hello'))
  expect(result.current).toBe('live')
  expect(invalidate).toHaveBeenCalledTimes(2)
})

it('says reconnecting if the network is back but the server is not', () => {
  const { result } = setup()
  goOffline()
  goOnline()
  step(() => vi.advanceTimersByTime(LIVE.graceMs))
  expect(result.current).toBe('reconnecting')
})

it('goes offline when a drop happens with no network', () => {
  const { result } = setup()
  online = false
  step(() => latest().emit('error'))
  expect(result.current).toBe('offline')
  step(() => vi.advanceTimersByTime(60_000))
  expect(sources()).toHaveLength(1)
})

it('does not open a stream while offline', () => {
  online = false
  const { result } = setup()
  expect(sources()).toHaveLength(0)
  expect(result.current).toBe('offline')
})

it('closes in the background and reconnects and resyncs when visible', () => {
  const { invalidate, result } = setup()
  step(() => latest().emit('hello'))
  step(() => latest().emit('error')) // a pending retry and grace timer...

  setVisibility('hidden')
  step(() => vi.advanceTimersByTime(60_000))
  expect(sources()).toHaveLength(1) // ...are cancelled
  expect(result.current).toBe('live')

  setVisibility('visible')
  expect(sources()).toHaveLength(2)
  step(() => latest().emit('hello'))
  expect(invalidate).toHaveBeenCalledTimes(2)
})

it('waits for the screen before opening a stream in the background', () => {
  visibility = 'hidden'
  setup()
  expect(sources()).toHaveLength(0)
  setVisibility('visible')
  expect(sources()).toHaveLength(1)
})

it('cleans up on unmount', () => {
  const { invalidate, result, unmount } = setup()
  step(() => latest().emit('hello'))
  expect(result.current).toBe('live')
  step(() => latest().emit('error'))
  unmount()
  expect(sources()[0]!.closed).toBe(true)
  step(() => vi.advanceTimersByTime(60_000))
  window.dispatchEvent(new Event('online'))
  document.dispatchEvent(new Event('visibilitychange'))
  expect(sources()).toHaveLength(1)
  expect(invalidate).toHaveBeenCalledTimes(1)
})

it('shows a strip while reconnecting or offline', () => {
  function Harness() {
    useLiveUpdates()
    return <LiveStrip />
  }
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Harness />
    </QueryClientProvider>,
  )
  const strip = screen.getByRole('status')
  expect(strip).toBeEmptyDOMElement()

  step(() => latest().emit('error'))
  step(() => vi.advanceTimersByTime(LIVE.graceMs))
  expect(strip).toHaveTextContent('Reconnecting')

  goOffline()
  expect(strip).toHaveTextContent("You're offline")

  goOnline()
  step(() => latest().emit('hello'))
  expect(strip).toBeEmptyDOMElement()
})

it('fetches a loading screen again when a ping lands mid-load', async () => {
  vi.useRealTimers()
  const queryClient = new QueryClient()
  let release = () => {}
  let calls = 0
  const queryFn = vi.fn(async () => {
    calls += 1
    // The first fetch read the server before the change; it answers after the ping.
    if (calls === 1) await new Promise<void>((r) => (release = r))
    return calls
  })
  const observer = new QueryObserver(queryClient, { queryKey: ['x'], queryFn })
  const stop = observer.subscribe(() => {})
  await vi.waitFor(() => expect(queryFn).toHaveBeenCalledTimes(1))
  const synced = resync(queryClient)
  release()
  await synced
  expect(queryFn).toHaveBeenCalledTimes(2)
  expect(queryClient.getQueryData(['x'])).toBe(2)
  // Once there's data, one refetch per ping is enough.
  await resync(queryClient)
  expect(queryFn).toHaveBeenCalledTimes(3)
  stop()
})
