import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, jsonResponse, mockApi, renderApp } from '@/test/utils'

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1', teamId: 't1' }
const playing = {
  phase: 'playing',
  round_id: 'r1',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:10:00Z',
  next_round_id: 'r2',
  server_now: '2026-01-01T12:00:00Z',
}
const quiz = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  type: 'quiz',
  prompt: `Question ${id}`,
  ...over,
})
const rounds = [
  {
    id: 'r1',
    title: 'Warm-up',
    minutes: 10,
    double_points: true,
    challenges: [
      quiz('q1'),
      quiz('q2'),
      quiz('q3', { points: 3 }),
      { id: 'c4', type: 'guess', prompt: 'Guess the price' },
    ],
  },
  { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
]
const sub = (challenge_id: string, result: string, points: number, answer = 'x') => ({
  id: `s-${challenge_id}`,
  challenge_id,
  answer,
  player_id: 'p2',
  player_name: 'Bo',
  result,
  points,
  created_at: '2026-01-01T12:01:00Z',
})

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

const game = (clock: Record<string, unknown> = playing) =>
  gameView({ rounds, clock: { ...gameView().clock, ...clock } })

it('lists the round challenges with points and your team status', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => [sub('q1', 'correct', 2), sub('q2', 'incorrect', 0)],
  })
  renderApp(<App />, '/g/g1')
  await screen.findByText('Question q1')
  const items = screen.getAllByRole('listitem')
  const card = (text: string) => items.find((li) => within(li).queryByText(text))!
  await waitFor(() =>
    expect(within(card('Question q1')).getByText('✓ +2')).toBeInTheDocument(),
  )
  expect(within(card('Question q1')).getByText(/2 pts · x2/)).toBeInTheDocument()
  expect(within(card('Question q2')).getByText('✗')).toBeInTheDocument()
  expect(within(card('Question q3')).getByText('Open')).toBeInTheDocument()
  expect(within(card('Question q3')).getByText(/6 pts/)).toBeInTheDocument()
  expect(within(card('Guess the price')).getByText('Coming soon')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Question q3/ })).toHaveAttribute(
    'href',
    '/g/g1/c/q3',
  )
})

it('shows the last started round, closed, during a break', async () => {
  mockApi({
    'GET /api/games/g1': () =>
      game({ phase: 'break', round_id: null, next_round_id: 'r2' }),
  })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText('Question q1')).toBeInTheDocument()
  expect(screen.getAllByText('Closed')).toHaveLength(3)
})

it('shows no challenges in the lobby', async () => {
  mockApi({ 'GET /api/games/g1': () => game({ phase: 'lobby' }) })
  renderApp(<App />, '/g/g1')
  await screen.findByText('Waiting for the host to start')
  expect(screen.queryByText('Question q1')).not.toBeInTheDocument()
})

it('is read-only without a session: no submissions fetched', async () => {
  const calls = mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1')
  expect(await screen.findAllByText('Open')).toHaveLength(3)
  expect(calls.some((c) => c.url === '/api/me/submissions')).toBe(false)
})

it('submits an answer and shows the result', async () => {
  setSession(session)
  let submitted = false
  const calls = mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () =>
      submitted ? [sub('q1', 'correct', 2, 'Aisle 7')] : [],
    'POST /api/submissions': () => {
      submitted = true
      return jsonResponse(sub('q1', 'correct', 2, 'Aisle 7'), { status: 201 })
    },
  })
  renderApp(<App />, '/g/g1/c/q1')
  const button = await screen.findByRole('button', { name: 'Submit answer' })
  expect(button).toBeDisabled()
  expect(screen.getByText('Your team gets one answer.')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Your answer'), '  Aisle 7 ')
  await userEvent.click(button)
  expect(await screen.findByText("Your team's answer")).toBeInTheDocument()
  expect(screen.getByText('Aisle 7')).toBeInTheDocument()
  expect(screen.getByText(/Answered by Bo: ✓ \+2/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Submit answer' })).not.toBeInTheDocument()
  const post = calls.find((c) => c.method === 'POST')!
  expect(post.body).toEqual({ challenge_id: 'q1', answer: 'Aisle 7' })
  expect(post.headers.get('Authorization')).toBe('Bearer ptok')
  expect(await screen.findByText('Answer locked in')).toBeInTheDocument()
})

it('shows the server detail when a teammate answered first, then their answer', async () => {
  setSession(session)
  let taken = false
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => (taken ? [sub('q1', 'incorrect', 0, 'Nope')] : []),
    'POST /api/submissions': () => {
      taken = true
      return jsonResponse({ detail: 'Your team already answered this.' }, { status: 409 })
    },
  })
  renderApp(<App />, '/g/g1/c/q1')
  await userEvent.type(await screen.findByLabelText('Your answer'), 'Late')
  await userEvent.click(screen.getByRole('button', { name: 'Submit answer' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Your team already answered this.',
  )
  expect(await screen.findByText('Nope')).toBeInTheDocument()
  expect(screen.getByText(/Answered by Bo: ✗/)).toBeInTheDocument()
})

it('is read-only for non-players', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText(/join link/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Submit answer' })).not.toBeInTheDocument()
})

it('says when a challenge is closed, coming soon or missing', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game({ phase: 'break', round_id: null }),
    'GET /api/me/submissions': () => [],
  })
  const { unmount } = renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText("This challenge isn't open.")).toBeInTheDocument()
  unmount()
  vi.restoreAllMocks()
  mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
  const second = renderApp(<App />, '/g/g1/c/c4')
  expect(await screen.findByText('Coming soon.')).toBeInTheDocument()
  second.unmount()
  renderApp(<App />, '/g/g1/c/nope')
  expect(await screen.findByRole('alert')).toHaveTextContent('no such challenge')
})
