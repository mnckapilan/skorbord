import { screen, within } from '@testing-library/react'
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
  kind: 'text',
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
      { id: 'c4', type: 'guess', kind: 'number', prompt: 'Guess the price' },
      { id: 'c5', type: 'first_correct', kind: 'photo', prompt: 'Snap a hat' },
    ],
  },
  { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
]
const teams3 = [
  { id: 't1', name: 'Red', color: '#f00', players: [] },
  { id: 't2', name: 'Blue', color: '#00f', players: [] },
  { id: 't3', name: 'Green', color: '#0f0', players: [] },
  { id: 't4', name: 'Pink', color: '#f0f', players: [] },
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
  gameView({ rounds, teams: teams3, clock: { ...gameView().clock, ...clock } })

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

it('says when a challenge is closed or missing', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game({ phase: 'break', round_id: null }),
    'GET /api/me/submissions': () => [],
  })
  const { unmount } = renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText("This challenge isn't open.")).toBeInTheDocument()
  unmount()
  renderApp(<App />, '/g/g1/c/nope')
  expect(await screen.findByRole('alert')).toHaveTextContent('no such challenge')
})

it('links back to the round, shows the countdown and what other teams did', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [],
      challenges: [
        {
          challenge_id: 'q1',
          answers: [
            { team_id: 't2', result: 'correct', points: 2 },
            { team_id: 't3', result: 'incorrect', points: 0 },
          ],
        },
      ],
    }),
    'GET /api/me/submissions': () => [],
  })
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByRole('link', { name: '← Warm-up' })).toHaveAttribute(
    'href',
    '/g/g1/r/r1',
  )
  expect(screen.getByRole('heading', { name: 'Challenge 1' })).toBeInTheDocument()
  expect(screen.getByRole('timer')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Text answer' })).toBeInTheDocument()
  const others = screen.getByRole('region', { name: 'Other teams' })
  expect(within(others).getByText('✓ correct')).toBeInTheDocument()
  expect(within(others).getByText('✗ wrong')).toBeInTheDocument()
  expect(within(others).queryByText('Red')).not.toBeInTheDocument()
  expect(within(others).getAllByText('Not yet')).toHaveLength(1)
})

it('shows a disabled photo stub', async () => {
  setSession(session)
  mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
  renderApp(<App />, '/g/g1/c/c5')
  expect(await screen.findByText('Photo uploads are coming soon')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Take photo' })).toBeDisabled()
  expect(screen.getByRole('img', { name: 'Photo challenge' })).toBeInTheDocument()
})

it('shows a disabled number stub', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/c/c4')
  expect(await screen.findByText('Number answers are coming soon.')).toBeInTheDocument()
  expect(screen.getByLabelText('Your answer')).toBeDisabled()
  expect(screen.getByLabelText('Your answer')).toHaveAttribute('inputmode', 'decimal')
  expect(screen.getByRole('button', { name: 'Submit answer' })).toBeDisabled()
})

it('shows a text stub for a non-quiz text challenge', async () => {
  const text = { id: 'c6', type: 'guess', kind: 'text', prompt: 'Name it' }
  mockApi({
    'GET /api/games/g1': () =>
      gameView({
        rounds: [{ ...rounds[0]!, challenges: [text] }],
        clock: playing,
      }),
  })
  renderApp(<App />, '/g/g1/c/c6')
  expect(await screen.findByText('Text answers are coming soon.')).toBeInTheDocument()
})

it('item challenges ask for the item number from the price tag', async () => {
  setSession(session)
  const item = { id: 'i1', type: 'item', kind: 'text', prompt: 'A soft toy under £5' }
  const calls = mockApi({
    'GET /api/games/g1': () =>
      gameView({ rounds: [{ ...rounds[0]!, challenges: [item] }], clock: playing }),
    'GET /api/me/submissions': () => [],
    'POST /api/submissions': () =>
      jsonResponse(sub('i1', 'pending', 0, '002.638.50'), { status: 201 }),
  })
  renderApp(<App />, '/g/g1/c/i1')
  const input = await screen.findByLabelText('Item number')
  expect(input).toHaveAttribute('inputmode', 'decimal')
  expect(input).toHaveAttribute('placeholder', '002.638.50')
  expect(
    screen.getByText("It's on the price tag. Your team gets one answer."),
  ).toBeInTheDocument()
  await userEvent.type(input, '002.638.50')
  await userEvent.click(screen.getByRole('button', { name: 'Submit answer' }))
  const post = calls.find((c) => c.method === 'POST')
  expect(post?.body).toEqual({ challenge_id: 'i1', answer: '002.638.50' })
})
