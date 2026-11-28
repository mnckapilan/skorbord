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

const judged = (id: string, over: Record<string, unknown> = {}) => ({
  submission_id: id,
  challenge_id: 'q1',
  team_id: 't1',
  player_name: 'Ann',
  answer: `Answer ${id}`,
  photo_url: null,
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

it('judging log: photos show the picture and can be rejected', async () => {
  const calls = mockApi(
    base({
      'GET /api/games/g1': () => withRounds,
      'GET /api/games/g1/judging': () => [
        judged('p', {
          answer: null,
          photo_url: '/photos/abc.jpg',
          verdict: null,
          reason: null,
          decided_by: 'auto',
        }),
        judged('q', { answer: null, photo_url: '/photos/q.jpg', team_id: 'gone' }),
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
