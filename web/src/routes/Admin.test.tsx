import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { getAdminToken, setAdminToken } from '@/lib/session'
import { gameView, jsonResponse, mockApi, renderApp, type Calls } from '@/test/utils'

const team = {
  id: 't1',
  name: 'Red',
  color: '#ff0000',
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

const judged = (id: string, over: Record<string, unknown> = {}) => ({
  submission_id: id,
  challenge_id: 'q1',
  team_id: 't1',
  player_name: 'Ann',
  answer: `Answer ${id}`,
  photo_url: null,
  photo_urls: [] as string[],
  result: 'correct',
  verdict: 'correct',
  reason: 'Matches the answer.',
  decided_by: 'model',
  created_at: '2026-01-01T12:01:00Z',
  ...over,
})
const withRounds = gameView({
  rounds: [
    {
      id: 'r1',
      title: 'Warm-up',
      minutes: 10,
      double_points: false,
      challenges: [
        { id: 'q0', type: 'quiz', kind: 'text', prompt: 'First' },
        { id: 'q1', type: 'quiz', kind: 'text', prompt: 'Where is the exit?' },
      ],
    },
  ],
})

const base = (over: Record<string, unknown> = {}) => ({
  'GET /api/games/g1': () => gameView(),
  'GET /api/games/g1/judging': () => [],
  'GET /api/games/g1/admin': () => ({
    join_code: 'K7QHPX',
    teams: [team],
    unassigned: [],
  }),
  'GET /api/games/g1/adjustments': () => [],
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
    await screen.findByRole('button', { name: 'Copy join link' }),
  ).toBeInTheDocument()
  expect(getAdminToken('g1')).toBe('fromhash')
  expect(calls.find((c) => c.url.endsWith('/admin'))!.headers.get('X-Admin-Token')).toBe(
    'fromhash',
  )
})

it('leads back home to all your games', async () => {
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('link', { name: 'All games' }))
  expect(screen.getByRole('heading', { name: 'Your games' })).toBeInTheDocument()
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
  mockApi(
    base({
      'GET /api/games/g1/admin': () => ({
        join_code: 'K7QHPX',
        teams: [],
        unassigned: [],
      }),
    }),
  )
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

it('shows the game code and copies its join link, never via the share sheet', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  const share = vi.fn()
  vi.stubGlobal('navigator', { clipboard: { writeText }, share })
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  const code = await screen.findByRole('region', { name: 'Game code' })
  expect(within(code).getByText('K7QHPX')).toBeInTheDocument()
  await userEvent.click(within(code).getByRole('button', { name: 'Copy join link' }))
  expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/join/K7QHPX`)
  expect(share).not.toHaveBeenCalled()
  expect(await screen.findByText('Join link copied')).toBeInTheDocument()
})

it('moves players between teams, including ones not in a team yet', async () => {
  const blue = { ...team, id: 't2', name: 'Blue', color: '#00f', players: [] }
  const view = {
    join_code: 'K7QHPX',
    teams: [team, blue],
    unassigned: [{ id: 'p2', name: 'Bob' }],
  }
  const calls = mockApi(
    base({
      'GET /api/games/g1/admin': () => view,
      'PUT /api/games/g1/players/p2/team': () => view,
      'PUT /api/games/g1/players/p1/team': () => view,
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const loners = await screen.findByRole('list', { name: 'Not in a team players' })
  await userEvent.selectOptions(within(loners).getByLabelText('Move Bob to'), 'Red')
  const red = screen.getByRole('list', { name: 'Red players' })
  // Only other teams are offered.
  const moveAnn = within(red).getByLabelText('Move Ann to')
  expect(within(moveAnn).queryByRole('option', { name: 'Red' })).not.toBeInTheDocument()
  await userEvent.selectOptions(moveAnn, 'Blue')
  await waitFor(() => expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(2))
  const puts = calls.filter((c) => c.method === 'PUT')
  expect(puts.map((c) => [c.url, c.body])).toEqual([
    ['/api/games/g1/players/p2/team', { team_id: 't1' }],
    ['/api/games/g1/players/p1/team', { team_id: 't2' }],
  ])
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

it('deletes a team after confirming', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const calls = mockApi(
    base({ 'DELETE /api/games/g1/teams/t1': () => new Response(null, { status: 204 }) }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete team' }))
  await waitFor(() => expect(calls.some((c) => c.method === 'DELETE')).toBe(true))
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

it('judging log: empty state', async () => {
  mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByText('No answers or photos yet.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Judging' })).toBeInTheDocument()
})

it('judging log: review items first, count in heading, row details', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1': () => withRounds,
      'GET /api/games/g1/judging': () => [
        judged('old', { created_at: '2026-01-01T12:00:00Z', decided_by: 'exact' }),
        judged('new', { created_at: '2026-01-01T12:05:00Z', decided_by: 'exact' }),
        judged('rev', {
          created_at: '2026-01-01T12:02:00Z',
          result: 'review',
          verdict: 'unsure',
          reason: 'Could be either.',
          decided_by: null,
        }),
        judged('wait', {
          result: 'checking',
          verdict: null,
          reason: null,
          decided_by: null,
        }),
      ],
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(
    await screen.findByRole('heading', { name: 'Judging · 1 to check' }),
  ).toBeInTheDocument()
  const rows = screen.getAllByText(/^Answer /).map((e) => e.textContent)
  expect(rows).toEqual(['Answer rev', 'Answer new', 'Answer wait', 'Answer old'])
  expect(
    calls.find((c) => c.url.endsWith('/judging'))!.headers.get('X-Admin-Token'),
  ).toBe('atok')
  const row = screen.getByText('Answer rev').closest('li')!
  expect(within(row).getByText('Red')).toBeInTheDocument()
  expect(within(row).getByText(/Challenge 2: Where is the exit\?/)).toBeInTheDocument()
  expect(within(row).getByText('Answered by Ann')).toBeInTheDocument()
  expect(within(row).getByText('Model is unsure: Could be either.')).toBeInTheDocument()
  expect(within(row).getByText('Decided by: Waiting')).toBeInTheDocument()
  expect(within(row).queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument()
  expect(within(row).getByText('Check this')).toBeInTheDocument()
  const old = screen.getByText('Answer old').closest('li')!
  expect(within(old).getByText('Decided by: Exact match')).toBeInTheDocument()
  expect(within(old).getByText('✓ Counts')).toBeInTheDocument()
  const wait = screen.getByText('Answer wait').closest('li')!
  expect(within(wait).getByText('Checking…')).toBeInTheDocument()
})

it('judging log: every photo of an answer, and the number a guess or saving counts with', async () => {
  const twoPhotoRounds = gameView({
    rounds: [
      {
        id: 'r1',
        title: 'Hunt',
        minutes: 10,
        double_points: false,
        challenges: [
          {
            id: 'q0',
            type: 'price_hunt',
            kind: 'photo',
            prompt: 'Dearest seat',
            photos: ['Price tag', 'Sitting on it'],
          },
          { id: 'q1', type: 'guess', kind: 'number', prompt: 'How many bags?' },
        ],
      },
    ],
  })
  mockApi(
    base({
      'GET /api/games/g1': () => twoPhotoRounds,
      'GET /api/games/g1/judging': () => [
        judged('s', {
          challenge_id: 'q0',
          answer: null,
          photo_url: '/photos/tag.jpg',
          photo_urls: ['/photos/tag.jpg', '/photos/sit.jpg'],
          value: 400,
        }),
        judged('g', {
          challenge_id: 'q1',
          answer: '20000',
          value: 21254,
          decided_by: 'auto',
          verdict: null,
        }),
      ],
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(await screen.findByRole('img', { name: 'From Red (photo 2)' })).toHaveAttribute(
    'src',
    '/photos/sit.jpg',
  )
  expect(screen.getByText('Photo 1: Price tag')).toBeInTheDocument()
  expect(screen.getByText('Photo 2: Sitting on it')).toBeInTheDocument()
  expect(screen.getByText('Saving: £400.00')).toBeInTheDocument()
  expect(screen.getByText('Answer: 21254')).toBeInTheDocument()
  const guess = screen.getByText('20000').closest('li')!
  expect(within(guess).getByText('In the running')).toBeInTheDocument()
  expect(within(guess).getByText('Decided by: Closest guess scores')).toBeInTheDocument()
  expect(within(guess).queryByRole('button', { name: 'Approve' })).toBeNull()
  expect(within(guess).getByRole('button', { name: 'Reject' })).toBeInTheDocument()
})

it('judging log: photos show the picture and can be rejected', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1': () => withRounds,
      'GET /api/games/g1/judging': () => [
        judged('p', {
          answer: null,
          photo_url: '/photos/abc.jpg',
          photo_urls: ['/photos/abc.jpg'],
          verdict: null,
          reason: null,
          decided_by: 'auto',
        }),
        judged('q', {
          answer: null,
          photo_url: '/photos/q.jpg',
          photo_urls: ['/photos/q.jpg'],
          team_id: 'gone',
        }),
      ],
      'POST /api/games/g1/submissions/p/review': () => judged('p'),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const img = await screen.findByRole('img', { name: 'From Red' })
  expect(img).toHaveAttribute('src', '/photos/abc.jpg')
  expect(img.closest('a')).toHaveAttribute('href', '/photos/abc.jpg')
  expect(screen.getByRole('img', { name: 'From a team' })).toBeInTheDocument()
  const row = img.closest('li')!
  expect(within(row).getByText('Decided by: Counts on upload')).toBeInTheDocument()
  expect(within(row).getByText('✓ Counts')).toBeInTheDocument()
  await userEvent.click(within(row).getByRole('button', { name: 'Reject' }))
  await waitFor(() =>
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({
      decision: 'rejected',
    }),
  )
})

it('judging: approve, reject and clear post the decision', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1': () => withRounds,
      'GET /api/games/g1/judging': () => [
        judged('a', { decided_by: 'host', result: 'correct' }),
        judged('b', { result: 'review', decided_by: null }),
      ],
      'POST /api/games/g1/submissions/a/review': () => judged('a'),
      'POST /api/games/g1/submissions/b/review': () => judged('b'),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const b = (await screen.findByText('Answer b')).closest('li')!
  const a = screen.getByText('Answer a').closest('li')!
  expect(within(a).getByRole('button', { name: 'Approve' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  expect(within(a).getByRole('button', { name: 'Reject' })).toHaveAttribute(
    'aria-pressed',
    'false',
  )
  expect(within(b).getByRole('button', { name: 'Approve' })).toHaveAttribute(
    'aria-pressed',
    'false',
  )
  await userEvent.click(within(b).getByRole('button', { name: 'Reject' }))
  await userEvent.click(within(a).getByRole('button', { name: 'Clear' }))
  await userEvent.click(within(b).getByRole('button', { name: 'Approve' }))
  await waitFor(() =>
    expect(calls.filter((c) => c.url.endsWith('/review'))).toHaveLength(3),
  )
  const reviews = calls.filter((c) => c.url.endsWith('/review'))
  expect(reviews.map((c) => [c.url.split('/').at(-2), c.body])).toEqual([
    ['b', { decision: 'rejected' }],
    ['a', { decision: 'clear' }],
    ['b', { decision: 'approved' }],
  ])
  expect(reviews[0]!.headers.get('X-Admin-Token')).toBe('atok')
})

it('judging: a rejected host decision marks Reject as pressed', async () => {
  mockApi(
    base({
      'GET /api/games/g1/judging': () => [
        judged('a', { decided_by: 'host', result: 'incorrect' }),
      ],
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const row = (await screen.findByText('Answer a')).closest('li')!
  expect(within(row).getByRole('button', { name: 'Reject' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  expect(within(row).getByText('Decided by: Host')).toBeInTheDocument()
  expect(within(row).getByText(/Challenge \?: q1/)).toBeInTheDocument()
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

it('judging log: shows the catalogue item and the price that counts', async () => {
  const candle = {
    item_no: '20608733',
    item_type: 'ART',
    name: 'HÖKGÖK',
    type: 'Scented candle in glass',
    measure: null,
    design: 'Vanilla',
    price_gbp: 0.5,
    previous_price_gbp: null,
    category: 'Decoration',
    rating: null,
    rating_count: null,
    url: null,
    image: null,
    in_range: true,
    quantity: 9880,
    stock_level: 'HIGH_IN_STOCK',
    locations: [{ area: 'Markethall', aisle: null, bin: null }],
    packages: [],
  }
  mockApi(
    base({
      'GET /api/games/g1': () => withRounds,
      'GET /api/games/g1/judging': () => [
        judged('cat', {
          answer: null,
          photo_url: '/photos/tag.jpg',
          photo_urls: ['/photos/tag.jpg'],
          verdict: 'correct',
          reason: 'HÖKGÖK Scented candle in glass · £0.50',
          source: 'catalogue',
          decided_by: 'catalogue',
          item: candle,
          price_gbp: 0.5,
        }),
        judged('model', { created_at: '2026-01-01T12:00:00Z', source: 'model' }),
      ],
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  expect(
    await screen.findByText(
      'Catalogue says correct: HÖKGÖK Scented candle in glass · £0.50',
    ),
  ).toBeInTheDocument()
  expect(screen.getByText('In the catalogue')).toBeInTheDocument()
  expect(screen.getByText('206.087.33 · £0.50 · 9880 in stock')).toBeInTheDocument()
  expect(screen.getByText('Counts at £0.50')).toBeInTheDocument()
  expect(screen.getByText('Decided by: Catalogue')).toBeInTheDocument()
  expect(screen.getByText('Model says correct: Matches the answer.')).toBeInTheDocument()
})

it('points: gives or takes points with a reason and undoes them', async () => {
  const blue = { ...team, id: 't2', name: 'Blue', color: '#00f' }
  let list = [
    {
      id: 'a1',
      team_id: 't1',
      points: -2,
      reason: 'Misread tag',
      created_at: '2026-01-01T12:01:00Z',
    },
  ]
  const calls = mockApi(
    base({
      'GET /api/games/g1/admin': () => ({
        join_code: 'K7QHPX',
        teams: [team, blue],
        unassigned: [],
      }),
      'GET /api/games/g1/adjustments': () => list,
      'POST /api/games/g1/adjustments': () => {
        list = [
          ...list,
          { ...list[0]!, id: 'a2', team_id: 't2', points: 3, reason: 'Selfie' },
        ]
        return jsonResponse(list[1], { status: 201 })
      },
      'DELETE /api/games/g1/adjustments/a1': () => new Response(null, { status: 204 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const section = await screen.findByRole('region', { name: 'Points' })
  const history = await within(section).findByRole('list', {
    name: 'Points given and taken',
  })
  expect(history).toHaveTextContent('−2RedMisread tag')

  const send = within(section).getByRole('button', { name: 'Pick a team' })
  expect(send).toBeDisabled()
  await userEvent.click(within(section).getByRole('button', { name: 'Blue' }))
  expect(within(section).getByRole('button', { name: 'Blue' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  const fewer = within(section).getByRole('button', { name: '5 fewer' })
  expect(fewer).not.toBeDisabled()
  const more = within(section).getByRole('button', { name: '5 more' })
  await userEvent.click(more)
  await userEvent.click(more)
  await userEvent.click(fewer)
  expect(within(section).getByTestId('amount')).toHaveTextContent('15')
  await userEvent.click(fewer)
  await userEvent.click(fewer)
  expect(within(section).getByTestId('amount')).toHaveTextContent('5')
  expect(fewer).toBeDisabled()
  await userEvent.click(more)
  await userEvent.click(more)
  const give = within(section).getByRole('button', { name: 'Give 15 pts to Blue' })
  expect(give).toBeDisabled() // no reason yet
  await userEvent.type(within(section).getByLabelText('Reason'), ' Selfie ')
  await userEvent.click(give)
  await waitFor(() => expect(post(calls, '/api/games/g1/adjustments')).toBeDefined())
  expect(post(calls, '/api/games/g1/adjustments')!.body).toEqual({
    team_id: 't2',
    points: 15,
    reason: 'Selfie',
  })
  await waitFor(() => expect(within(section).getByLabelText('Reason')).toHaveValue(''))
  expect(within(section).getByTestId('amount')).toHaveTextContent('10')
  expect(await within(history).findByText('Selfie')).toBeInTheDocument()

  await userEvent.click(within(section).getByRole('button', { name: /Take/ }))
  expect(
    within(section).getByRole('button', { name: 'Take 10 pts from Blue' }),
  ).toBeInTheDocument()

  await userEvent.click(
    within(history).getByRole('button', { name: 'Undo −2 for Red: Misread tag' }),
  )
  await waitFor(() =>
    expect(
      calls.some(
        (c) => c.method === 'DELETE' && c.url === '/api/games/g1/adjustments/a1',
      ),
    ).toBe(true),
  )
})

it('points: takes points, caps the amount and shows list errors', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1/adjustments': () =>
        jsonResponse({ detail: 'No list.' }, { status: 500 }),
      'POST /api/games/g1/adjustments': () => jsonResponse({}, { status: 201 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  const section = await screen.findByRole('region', { name: 'Points' })
  expect(await within(section).findByRole('alert')).toHaveTextContent('No list.')
  await userEvent.click(within(section).getByRole('button', { name: 'Red' }))
  await userEvent.click(within(section).getByRole('button', { name: /Take/ }))
  const more = within(section).getByRole('button', { name: '5 more' })
  for (let i = 0; i < 98; i++) fireEvent.click(more)
  expect(more).toBeDisabled()
  await userEvent.type(within(section).getByLabelText('Reason'), 'Cheated')
  fireEvent.submit(within(section).getByLabelText('Reason').closest('form')!)
  await waitFor(() => expect(post(calls, '/api/games/g1/adjustments')).toBeDefined())
  expect(post(calls, '/api/games/g1/adjustments')!.body).toMatchObject({ points: -500 })
})

it('points: hidden without teams; an empty form does not send', async () => {
  mockApi(
    base({
      'GET /api/games/g1/admin': () => ({
        join_code: 'K7QHPX',
        teams: [],
        unassigned: [],
      }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  await screen.findByRole('button', { name: 'Start Warm-up' })
  expect(screen.queryByRole('region', { name: 'Points' })).not.toBeInTheDocument()
})

it('points: submitting without a team or reason does nothing', async () => {
  const calls = mockApi(base())
  renderApp(<App />, '/g/g1/admin')
  const section = await screen.findByRole('region', { name: 'Points' })
  fireEvent.submit(within(section).getByLabelText('Reason').closest('form')!)
  expect(post(calls, '/api/games/g1/adjustments')).toBeUndefined()
})

it('deletes the game after confirming, forgets its admin link and goes home', async () => {
  const confirm = vi
    .spyOn(window, 'confirm')
    .mockReturnValueOnce(false)
    .mockReturnValue(true)
  const calls = mockApi(
    base({ 'DELETE /api/games/g1': () => new Response(null, { status: 204 }) }),
  )
  renderApp(<App />, '/g/g1/admin')
  const button = await screen.findByRole('button', { name: 'Delete game' })
  await userEvent.click(button)
  expect(calls.some((c) => c.method === 'DELETE')).toBe(false)
  await userEvent.click(button)
  expect(await screen.findByText('Game deleted')).toBeInTheDocument()
  expect(confirm).toHaveBeenCalledTimes(2)
  expect(calls.some((c) => c.method === 'DELETE' && c.url === '/api/games/g1')).toBe(true)
  expect(getAdminToken('g1')).toBeNull()
  expect(await screen.findByRole('link', { name: 'Create a game' })).toBeInTheDocument()
})

it('toasts when deleting the game fails', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  mockApi(
    base({
      'DELETE /api/games/g1': () => jsonResponse({ detail: 'Nope.' }, { status: 500 }),
    }),
  )
  renderApp(<App />, '/g/g1/admin')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete game' }))
  expect(await screen.findByText('Nope.')).toBeInTheDocument()
  expect(getAdminToken('g1')).toBe('atok')
})
