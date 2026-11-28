import { screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, mockApi, renderApp } from '@/test/utils'

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1', teamId: 't1' }
const quiz = (id: string) => ({ id, type: 'quiz', kind: 'text', prompt: `Q ${id}` })
const rounds = [
  {
    id: 'r1',
    title: 'Warm-up',
    minutes: 10,
    double_points: true,
    challenges: [quiz('q1'), quiz('q2')],
  },
  {
    id: 'r2',
    title: 'Finale',
    minutes: 20,
    double_points: false,
    challenges: [quiz('q3')],
  },
  { id: 'r3', title: 'Bonus', minutes: 5, double_points: true, challenges: [] },
]
const teams = [
  { id: 't1', name: 'Red', color: '#f00', players: [] },
  { id: 't2', name: 'Blue', color: '#00f', players: [] },
]
const clock = (over: Record<string, unknown>) => ({
  phase: 'lobby',
  round_id: null,
  round_started_at: null,
  deadline: null,
  next_round_id: 'r1',
  server_now: '2026-01-01T12:00:00Z',
  ...over,
})
const playing = clock({
  phase: 'playing',
  round_id: 'r2',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:20:00Z',
  next_round_id: 'r3',
})
const game = (c = playing) => gameView({ rounds, teams, clock: c })
const sub = (challenge_id: string, points: number) => ({
  id: `s-${challenge_id}`,
  challenge_id,
  answer: 'x',
  player_id: 'p1',
  player_name: 'Ann',
  result: 'correct',
  points,
  created_at: '2026-01-01T12:01:00Z',
})
const board = {
  teams: [],
  challenges: [
    {
      challenge_id: 'q3',
      answers: [
        { team_id: 't1', result: 'correct', points: 1 },
        { team_id: 't2', result: 'incorrect', points: 0 },
      ],
    },
    { challenge_id: 'q1', answers: [{ team_id: 't2', result: 'correct', points: 2 }] },
  ],
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

it('shows a banner and only upcoming rounds in the lobby', async () => {
  mockApi({ 'GET /api/games/g1': () => game(clock({})) })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText('Waiting for the host to start')).toBeInTheDocument()
  expect(screen.getByText('Warm-up · 10 min')).toBeInTheDocument()
  expect(screen.getByText('Up next')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: /Warm-up/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Q q1')).not.toBeInTheDocument()
})

it('highlights the live round with team counts and an open action', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => board,
    'GET /api/me/submissions': () => [sub('q1', 4), sub('q3', 1)],
  })
  renderApp(<App />, '/g/g1')
  const card = await screen.findByRole('link', { name: /LIVE/ })
  expect(card).toHaveAttribute('href', '/g/g1/r/r2')
  expect(await within(card).findByText('Your team: 1 of 1 done · +1')).toBeInTheDocument()
  expect(within(card).getByRole('timer')).toBeInTheDocument()
  expect(await within(card).findByText('Red 1')).toBeInTheDocument()
  expect(within(card).getByText('Blue 1')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open Finale' })).toHaveAttribute(
    'href',
    '/g/g1/r/r2',
  )
  const done = screen.getByRole('link', { name: 'Warm-up · Done · 1/2 · +4 pts' })
  expect(done).toHaveAttribute('href', '/g/g1/r/r1')
  expect(screen.getByText('Bonus · 5 min')).toBeInTheDocument()
})

it('shows plain Done rows without a session', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByRole('link', { name: 'Warm-up · Done' })).toBeInTheDocument()
  expect(screen.queryByText(/Your team/)).not.toBeInTheDocument()
})

it('shows the break banner, with the answers so far, without an action', async () => {
  mockApi({
    'GET /api/games/g1': () => game(clock({ phase: 'break', next_round_id: 'r2' })),
  })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText(/Break\. Next up: Finale/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See the answers so far' })).toHaveAttribute(
    'href',
    '/g/g1/results',
  )
  expect(screen.queryByRole('link', { name: /^Open/ })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Warm-up/ })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: /Finale/ })).not.toBeInTheDocument()
})

it('names the winner and leads to the results when the game is over', async () => {
  mockApi({
    'GET /api/games/g1': () => game(clock({ phase: 'finished', next_round_id: null })),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [
        { team_id: 't1', name: 'Red', color: '#f00', points: 9, rank: 1 },
        { team_id: 't2', name: 'Blue', color: '#00f', points: 4, rank: 2 },
      ],
      challenges: [],
    }),
  })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText('Red wins!')).toBeInTheDocument()
  expect(screen.getByText('Game over')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See the results' })).toHaveAttribute(
    'href',
    '/g/g1/results',
  )
  expect(screen.getAllByRole('link', { name: /Done/ })).toHaveLength(3)
})
