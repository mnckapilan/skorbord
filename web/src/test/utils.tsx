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

export const gameView = (over: Record<string, unknown> = {}) => ({
  id: 'g1',
  title: 'Store Showdown',
  rounds: [
    { id: 'r1', title: 'Warm-up', minutes: 10, double_points: true, challenges: [] },
    { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
  ],
  teams: [
    { id: 't1', name: 'Red', color: '#ff0000', players: [{ id: 'p1', name: 'Ann' }] },
  ],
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
