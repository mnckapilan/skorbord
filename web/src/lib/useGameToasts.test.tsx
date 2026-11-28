import { act, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, mockApi, renderApp } from '@/test/utils'

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

const game = () =>
  gameView({
    rounds: [
      {
        id: 'r1',
        title: 'Hunt',
        minutes: 30,
        double_points: false,
        challenges: [
          { id: 'q', type: 'quiz', kind: 'text', prompt: 'Q' },
          { id: 'race', type: 'first_correct', kind: 'photo', prompt: 'R' },
        ],
      },
    ],
    teams: [
      { id: 't1', name: 'Red', color: '#f00', players: [{ id: 'p1', name: 'Ann' }] },
      { id: 't2', name: 'Blue', color: '#00f', players: [] },
    ],
  })

const event = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  kind: 'correct',
  team_id: 't2',
  challenge_id: 'q',
  points: 20,
  place: null,
  reason: null,
  at: '2026-01-01T12:00:00Z',
  ...over,
})

const score = (team_id: string, points: number, rank: number) => ({
  team_id,
  name: team_id === 't1' ? 'Red' : 'Blue',
  color: '#000',
  points,
  hint_points: 0,
  adjust_points: 0,
  rank,
})

const TITLE = { selector: '[data-slot=toast-title]' }
const toastTitled = (text: string) => screen.findByText(text, TITLE)

function setup() {
  let events: object[] = [event('old')]
  let teams = [score('t1', 20, 1), score('t2', 10, 2)]
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/feed': () => ({ events }),
    'GET /api/games/g1/leaderboard': () => ({ teams, challenges: [] }),
  })
  setSession({ token: 'tok', gameId: 'g1', playerId: 'p1' })
  const { queryClient } = renderApp(<App />, '/g/g1/board')
  const live = async (next: { events?: object[]; teams?: typeof teams }) => {
    events = next.events ?? events
    teams = next.teams ?? teams
    await act(() => queryClient.invalidateQueries())
  }
  return { live }
}

it('lists the latest events on the board, from your point of view', async () => {
  setup()
  const latest = await screen.findByRole('region', { name: 'Latest' })
  expect(within(latest).getByText('Blue got #1 right')).toBeInTheDocument()
  expect(within(latest).getByText('+20 pts')).toBeInTheDocument()
})

it('toasts only news, one by one, and sums up a burst', async () => {
  const { live } = setup()
  await screen.findByRole('region', { name: 'Latest' })
  // What was there on load isn't news.
  expect(screen.queryByText('Blue got #1 right', TITLE)).toBeNull()

  await live({
    events: [
      event('new', {
        kind: 'race',
        challenge_id: 'race',
        team_id: 't1',
        points: 30,
        place: 1,
      }),
      event('old'),
    ],
  })
  expect(await toastTitled('You got #2 first')).toBeInTheDocument()

  const burst = ['a', 'b', 'c', 'd'].map((id) => event(id))
  await live({ events: [...burst, event('new'), event('old')] })
  expect(await toastTitled('4 new updates')).toBeInTheDocument()
})

it('toasts a new leader', async () => {
  const { live } = setup()
  await screen.findByRole('region', { name: 'Latest' })
  await live({ teams: [score('t2', 30, 1), score('t1', 20, 2)] })
  expect(await toastTitled('Blue takes the lead')).toBeInTheDocument()
  await live({ teams: [score('t1', 30, 1), score('t2', 30, 1)] }) // shared: no news
  await live({ teams: [score('t1', 40, 1), score('t2', 30, 2)] })
  expect(await toastTitled('You take the lead!')).toBeInTheDocument()
})
