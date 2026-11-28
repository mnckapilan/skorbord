import { act, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, mockApi, renderApp } from '@/test/utils'

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

const score = (id: string, name: string, points: number, rank: number) => ({
  team_id: id,
  name,
  color: '#00f',
  points,
  hint_points: 0,
  adjust_points: 0,
  rank,
})
const board = {
  teams: [
    { ...score('t1', 'Red', 5, 1), adjust_points: 2 },
    { ...score('t2', 'Blue', 5, 1), adjust_points: -1 },
    { ...score('t3', 'Green', 2, 3), hint_points: 2 },
  ],
  challenges: [],
}
const game = () =>
  gameView({
    teams: [
      {
        id: 't1',
        name: 'Red',
        color: '#f00',
        players: [
          { id: 'p1', name: 'Ann' },
          { id: 'p2', name: 'Bo' },
        ],
      },
      { id: 't2', name: 'Blue', color: '#00f', players: [] },
      { id: 't3', name: 'Green', color: '#0f0', players: [] },
    ],
  })

it('ranks teams with shared ranks, points and players', async () => {
  mockApi({ 'GET /api/games/g1': game, 'GET /api/games/g1/leaderboard': () => board })
  renderApp(<App />, '/g/g1/board')
  await screen.findByText('Red')
  const items = Array.from(document.querySelectorAll('ol > li'))
  expect(items.map((li) => li.textContent)).toEqual([
    '1Red5+2 from the hostAnn, Bo',
    '1Blue5−1 from the host',
    '3Green2−2 for hints',
  ])
  expect(document.querySelector('[aria-current="true"]')).toBeNull()
})

it('highlights your team, wherever you are now', async () => {
  setSession({ token: 'ptok', gameId: 'g1', playerId: 'p1' })
  let view = game() as {
    teams: { id: string; players: { id: string; name: string }[] }[]
  }
  mockApi({
    'GET /api/games/g1': () => view,
    'GET /api/games/g1/leaderboard': () => board,
  })
  const { queryClient } = renderApp(<App />, '/g/g1/board')
  expect(await screen.findByText('Red (you)')).toBeInTheDocument()
  expect(screen.getAllByText(/\(you\)/)).toHaveLength(1)
  expect(document.querySelector('[aria-current="true"]')).toHaveTextContent('Red')
  // Ann switches to Blue: the board follows.
  const ann = { id: 'p1', name: 'Ann' }
  view = {
    ...view,
    teams: view.teams.map((t) => ({
      ...t,
      players: t.id === 't2' ? [ann] : t.players.filter((p) => p.id !== 'p1'),
    })),
  }
  await act(() => queryClient.invalidateQueries())
  expect(await screen.findByText('Blue (you)')).toBeInTheDocument()
})

it('handles no teams and errors', async () => {
  mockApi({
    'GET /api/games/g1': () => gameView({ teams: [] }),
    'GET /api/games/g1/leaderboard': () => ({ teams: [], challenges: [] }),
  })
  const { unmount } = renderApp(<App />, '/g/g1/board')
  expect(await screen.findByText(/No teams yet/)).toBeInTheDocument()
  unmount()
  vi.restoreAllMocks()
  mockApi({ 'GET /api/games/g1': game })
  renderApp(<App />, '/g/g1/board')
  expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
})
