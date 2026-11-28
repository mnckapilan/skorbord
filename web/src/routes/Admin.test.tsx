import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { getAdminToken, setAdminToken } from '@/lib/session'
import { gameView, jsonResponse, mockApi, renderApp, type Calls } from '@/test/utils'

const team = {
  id: 't1',
  name: 'Red',
  color: '#ff0000',
  invite_code: 'code123',
  players: [{ id: 'p1', name: 'Ann' }],
}
const playing = {
  phase: 'playing',
  round_id: 'r1',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:10:00Z',
  next_round_id: 'r2',
  server_now: '2026-01-01T12:00:00Z',
}

const base = (over: Record<string, unknown> = {}) => ({
  'GET /api/games/g1': () => gameView(),
  'GET /api/games/g1/admin': () => ({ teams: [team] }),
  ...over,
})

const post = (calls: Calls, url: string) =>
  calls.find((c) => c.method === 'POST' && c.url === url)

beforeEach(() => {
  localStorage.clear()
  setAdminToken('g1', 'atok')
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('ingests #token from the hash, stores it and strips the hash', async () => {
  localStorage.clear()
  const calls = mockApi(base())
  renderApp(<App />, '/g/g1/admin#token=fromhash')
  expect(
    await screen.findByRole('button', { name: 'Copy invite link' }),
  ).toBeInTheDocument()
  expect(getAdminToken('g1')).toBe('fromhash')
  expect(calls.find((c) => c.url.endsWith('/admin'))!.headers.get('X-Admin-Token')).toBe(
    'fromhash',
  )
})

it('without a token the admin screen explains itself', () => {
  localStorage.clear()
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  expect(screen.getByRole('alert')).toHaveTextContent(/admin link/)
})

it('shows other server errors as they are', async () => {
  mockApi(
    base({
      'GET /api/games/g1/admin': () =>
        jsonResponse({ detail: 'Something broke.' }, { status: 500 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByRole('alert')).toHaveTextContent('Something broke.')
  expect(getAdminToken('g1')).toBe('atok')
})

it('start round: primary sticky action posts to rounds/next', async () => {
  const calls = mockApi(base({ 'POST /api/games/g1/rounds/next': () => playing }))
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Start Warm-up' }))
  await waitFor(() => expect(post(calls, '/api/games/g1/rounds/next')).toBeDefined())
  expect(post(calls, '/api/games/g1/rounds/next')!.headers.get('X-Admin-Token')).toBe(
    'atok',
  )
})

it('start is disabled with no teams', async () => {
  mockApi(base({ 'GET /api/games/g1/admin': () => ({ teams: [] }) }))
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByRole('button', { name: 'Start Warm-up' })).toBeDisabled()
})

it('end round and +5 min while playing', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1': () => gameView({ clock: playing }),
      'POST /api/games/g1/rounds/end': () => ({ ...playing, phase: 'break' }),
      'POST /api/games/g1/rounds/extend': () => playing,
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: '+5 min' }))
  await waitFor(() => expect(post(calls, '/api/games/g1/rounds/extend')).toBeDefined())
  expect(post(calls, '/api/games/g1/rounds/extend')!.body).toEqual({ minutes: 5 })
  await userEvent.click(screen.getByRole('button', { name: 'End round now' }))
  await waitFor(() => expect(post(calls, '/api/games/g1/rounds/end')).toBeDefined())
})

it('add team posts the name and clears the input', async () => {
  const calls = mockApi(
    base({ 'POST /api/games/g1/teams': () => ({ ...team, id: 't2' }) }),
  )
  renderApp(<App />, '/g/g1/admin')
  const input = await screen.findByLabelText('New team name')
  const add = screen.getByRole('button', { name: 'Add team' })
  expect(add).toBeDisabled()
  await userEvent.type(input, 'Blue')
  await userEvent.click(add)
  await waitFor(() => expect(post(calls, '/api/games/g1/teams')).toBeDefined())
  expect(post(calls, '/api/games/g1/teams')!.body).toEqual({ name: 'Blue' })
  await waitFor(() => expect(input).toHaveValue(''))
})

it('copy invite link copies to the clipboard, never the share sheet', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  const share = vi.fn()
  vi.stubGlobal('navigator', { clipboard: { writeText }, share })
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Copy invite link' }))
  expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/join/code123`)
  expect(share).not.toHaveBeenCalled()
  expect(await screen.findByText('Red invite link copied')).toBeInTheDocument()
})

it('copies the admin link with the token in the hash', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Copy admin link' }))
  expect(writeText).toHaveBeenCalledWith(
    `${window.location.origin}/g/g1/admin#token=atok`,
  )
})

it('edits a team', async () => {
  const calls = mockApi(
    base({ 'PATCH /api/games/g1/teams/t1': () => ({ ...team, name: 'Crimson' }) }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit team' }))
  const name = screen.getByLabelText('Team name')
  await userEvent.clear(name)
  await userEvent.type(name, 'Crimson')
  await userEvent.click(screen.getByRole('button', { name: 'Save team' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true))
  expect(calls.find((c) => c.method === 'PATCH')!.body).toEqual({
    name: 'Crimson',
    color: '#ff0000',
  })
})

it('rotates the invite and deletes a team after confirming', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const calls = mockApi(
    base({
      'POST /api/games/g1/teams/t1/rotate-invite': () => team,
      'DELETE /api/games/g1/teams/t1': () => new Response(null, { status: 204 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'New invite link' }))
  await userEvent.click(screen.getByRole('button', { name: 'Delete team' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE')).toBe(true))
  expect(post(calls, '/api/games/g1/teams/t1/rotate-invite')).toBeDefined()
})

it('does nothing when a confirm is declined', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(false)
  const calls = mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete team' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove Ann' }))
  expect(calls.every((c) => c.method === 'GET')).toBe(true)
})

it('removes a player after confirming and toasts a server error', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const calls = mockApi(
    base({
      'DELETE /api/games/g1/players/p1': () =>
        jsonResponse({ detail: 'This player already has submissions.' }, { status: 409 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const roster = await screen.findByRole('list', { name: 'Red players' })
  expect(within(roster).getByText('Ann')).toBeInTheDocument()
  await userEvent.click(within(roster).getByRole('button', { name: 'Remove Ann' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE')).toBe(true))
  expect(
    await screen.findByText('This player already has submissions.'),
  ).toBeInTheDocument()
})

it('ignores a mangled #token (e.g. a literal "…") instead of crashing fetch', async () => {
  localStorage.clear()
  const calls = mockApi(base())
  renderApp(<App />, '/g/g1/admin#token=%E2%80%A6')
  expect(await screen.findByRole('alert')).toHaveTextContent('valid admin link')
  expect(getAdminToken('g1')).toBeNull()
  expect(calls.some((c) => c.url.endsWith('/admin'))).toBe(false)
})

it('ignores a non-token value already in storage', async () => {
  localStorage.setItem('skorbord.admin', JSON.stringify({ g1: '…' }))
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByRole('alert')).toHaveTextContent('valid admin link')
})

it('forgets a token the server rejects', async () => {
  mockApi(
    base({
      'GET /api/games/g1/admin': () =>
        jsonResponse({ detail: 'Admin access required.' }, { status: 403 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByRole('alert')).toHaveTextContent('valid admin link')
  await waitFor(() => expect(getAdminToken('g1')).toBeNull())
})

const status = (over: Record<string, unknown> = {}) => ({
  loaded: true,
  snapshot_date: '2026-11-28',
  fetched_at: '2026-11-28T14:27:23+00:00',
  store: '144',
  products: 19200,
  missing_items: [],
  ...over,
})
const location = (
  aisle: string | null,
  bin: string | null,
  area: string | null = 'Self serve',
) => ({
  area,
  aisle,
  bin,
})
const item = (over: Record<string, unknown> = {}) => ({
  item_no: '00263850',
  item_type: 'ART',
  name: 'BILLY',
  type: 'Bookcase',
  measure: '80x28x202 cm',
  design: 'white',
  price_gbp: 55,
  previous_price_gbp: null,
  category: 'Storage furniture',
  rating: 4.5,
  rating_count: 2148,
  url: null,
  image: null,
  in_range: true,
  quantity: 122,
  stock_level: 'HIGH_IN_STOCK',
  locations: [location('07', '00')],
  packages: [],
  ...over,
})

it('catalogue: shows the snapshot and looks items up', async () => {
  const malm = item({
    item_no: '29006978',
    item_type: 'SPR',
    name: 'MALM',
    type: 'Bed frame',
    design: null,
    price_gbp: null,
    in_range: false,
    quantity: null,
    locations: [],
    packages: [
      {
        item_no: '90124534',
        name: 'MALM',
        type: null,
        quantity: 253,
        locations: [location('51', '16')],
      },
      {
        item_no: '50278726',
        name: null,
        type: null,
        quantity: 1,
        locations: [location('51', null)],
      },
    ],
  })
  const lamp = item({
    item_no: '30000001',
    name: 'FADO',
    type: 'Lamp',
    quantity: null,
    locations: [location(null, null, 'Markethall'), location(null, null, null)],
  })
  const bare = item({ item_no: '40000002', name: 'X', locations: [] })
  const calls = mockApi(
    base({
      'GET /api/games/g1/catalogue': () => status(),
      'GET /api/games/g1/catalogue/items?q=billy%20malm': () => [
        item(),
        malm,
        lamp,
        bare,
      ],
      'GET /api/games/g1/catalogue/items?q=nothing': () => [],
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(
    await screen.findByText('Snapshot 2026-11-28: 19,200 products'),
  ).toBeInTheDocument()
  const search = screen.getByRole('button', { name: 'Look up' })
  expect(search).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Look up an item'), ' billy malm ')
  await userEvent.click(search)
  expect(
    await screen.findByText('002.638.50 · £55.00 · 122 in stock'),
  ).toBeInTheDocument()
  expect(screen.getByText('Aisle 07/00')).toBeInTheDocument()
  expect(screen.getByText('290.069.78 · No price · Not sold here')).toBeInTheDocument()
  expect(screen.getByText('Aisle 51/16, Aisle 51')).toBeInTheDocument()
  expect(screen.getByText('300.000.01 · £55.00 · Stock unknown')).toBeInTheDocument()
  expect(screen.getByText('Markethall, ?')).toBeInTheDocument()
  expect(screen.getByText('No location')).toBeInTheDocument()
  const lookup = calls.find((c) => c.url.includes('/catalogue/items'))!
  expect(lookup.headers.get('X-Admin-Token')).toBe('atok')
  await userEvent.clear(screen.getByLabelText('Look up an item'))
  await userEvent.type(screen.getByLabelText('Look up an item'), 'nothing')
  await userEvent.click(search)
  expect(await screen.findByText('Nothing matches “nothing”.')).toBeInTheDocument()
})

it('catalogue: explains when it is missing or out of date', async () => {
  mockApi(
    base({
      'GET /api/games/g1/catalogue': () =>
        status({
          loaded: false,
          snapshot_date: null,
          products: 0,
          missing_items: ['00263850'],
        }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(
    await screen.findByText('Not loaded. Answers that need it wait for you to decide.'),
  ).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('00263850')
  expect(screen.queryByLabelText('Look up an item')).not.toBeInTheDocument()
})

it('catalogue: shows lookup errors', async () => {
  mockApi(
    base({
      'GET /api/games/g1/catalogue': () => status(),
      'GET /api/games/g1/catalogue/items?q=x': () =>
        jsonResponse({ detail: 'IKEA catalogue not found.' }, { status: 404 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.type(await screen.findByLabelText('Look up an item'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Look up' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('IKEA catalogue not found.')
})
