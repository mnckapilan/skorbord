import { vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'

export function renderApp(ui: ReactElement, route = '/') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  }
}

export function jsonResponse(body: unknown, init?: ResponseInit) {
  return new Response(JSON.stringify(body), {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
}

type Handler = (init: RequestInit) => Response | object
export type Calls = { method: string; url: string; body: unknown; headers: Headers }[]

/** Mock fetch by "METHOD /path" keys. Returns the recorded calls. Unknown routes 404. */
export function mockApi(routes: Record<string, Handler>): Calls {
  const calls: Calls = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((input, init = {}) => {
    const url =
      typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const method = init.method ?? 'GET'
    calls.push({
      method,
      url,
      body:
        typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
      headers: new Headers(init.headers),
    })
    const handler = routes[`${method} ${url}`]
    if (!handler)
      return Promise.resolve(jsonResponse({ detail: 'Not found.' }, { status: 404 }))
    const out = handler(init)
    return Promise.resolve(out instanceof Response ? out : jsonResponse(out))
  })
  return calls
}

type RoundFixture = { challenges: Record<string, unknown>[] } & Record<string, unknown>

/** Fill in the fields the server always sends for a challenge (e.g. `photos`). */
const withDefaults = (rounds: RoundFixture[]) =>
  rounds.map((r) => ({
    ...r,
    challenges: r.challenges.map((c) => ({
      photos: [],
      locks: 'never',
      reveal: 'now',
      ...c,
    })),
  }))

export const gameView = (over: Record<string, unknown> = {}) => ({
  ...gameViewRaw(over),
  ...(over.rounds ? { rounds: withDefaults(over.rounds as RoundFixture[]) } : {}),
})

const gameViewRaw = (over: Record<string, unknown> = {}) => ({
  id: 'g1',
  title: 'Store Showdown',
  rounds: [
    { id: 'r1', title: 'Warm-up', minutes: 10, double_points: true, challenges: [] },
    { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
  ],
  teams: [
    { id: 't1', name: 'Red', color: '#ff0000', players: [{ id: 'p1', name: 'Ann' }] },
  ],
  unassigned: [],
  clock: {
    phase: 'lobby',
    round_id: null,
    round_started_at: null,
    deadline: null,
    next_round_id: 'r1',
    server_now: '2026-01-01T12:00:00Z',
  },
  ...over,
})

/** A stand-in XMLHttpRequest (for photo uploads). `respond` / `fail` finish the last request. */
export class FakeXHR {
  static last: FakeXHR | null = null
  method = ''
  url = ''
  headers: Record<string, string> = {}
  body: FormData | null = null
  status = 0
  statusText = ''
  responseText = ''
  upload: {
    onprogress: ((e: ProgressEvent) => void) | null
    onload: (() => void) | null
  } = { onprogress: null, onload: null }
  aborted = false
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  ontimeout: (() => void) | null = null

  constructor() {
    FakeXHR.last = this
  }
  open(method: string, url: string) {
    this.method = method
    this.url = url
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value
  }
  send(body: FormData) {
    this.body = body
  }
  progress(loaded: number, total: number) {
    this.upload.onprogress?.({ lengthComputable: true, loaded, total } as ProgressEvent)
  }
  respond(status: number, body: unknown, statusText = '') {
    this.status = status
    this.statusText = statusText
    this.responseText = typeof body === 'string' ? body : JSON.stringify(body)
    this.onload?.()
  }
  /** The whole body went up; now waiting for the response. */
  sent() {
    this.upload.onload?.()
  }
  fail() {
    this.onerror?.()
  }
  abort() {
    this.aborted = true
  }
}

export function stubXHR() {
  FakeXHR.last = null
  vi.stubGlobal('XMLHttpRequest', FakeXHR)
}
