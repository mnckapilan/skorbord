import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, jsonResponse, mockApi, renderApp } from '@/test/utils'

beforeEach(() => {
  localStorage.clear()
  setSession({ token: 'ptok', gameId: 'g1', playerId: 'p1' })
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const ann = { id: 'p1', name: 'Ann' }
const bob = { id: 'p2', name: 'Bob' }
const red = { id: 't1', name: 'Red', color: '#f00', players: [bob] }
const blue = { id: 't2', name: 'Blue', color: '#00f', players: [] }
const me = (over: Record<string, unknown> = {}) => ({
  player_id: 'p1',
  name: 'Ann',
  game_id: 'g1',
  team_id: null,
  join_code: 'K7QHPX',
  can_change_team: true,
  ...over,
})
const playing = {
  phase: 'playing',
  round_id: 'r1',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:10:00Z',
  next_round_id: 'r2',
  server_now: '2026-01-01T12:01:00Z',
}

it('leads home to play a different game', async () => {
  mockApi({
    'GET /api/games/g1': () => gameView({ teams: [{ ...red, players: [ann] }] }),
    'GET /api/me': () => me({ team_id: 't1' }),
  })
  renderApp(<App />, '/g/g1/team')
  await userEvent.click(
    await screen.findByRole('link', { name: 'Play a different game' }),
  )
  expect(await screen.findByRole('link', { name: 'Continue' })).toHaveAttribute(
    'href',
    '/g/g1',
  )
})

it('without a team: pick one from the list and join it from the bar', async () => {
  let view = gameView({ teams: [red, blue], unassigned: [ann] })
  const calls = mockApi({
    'GET /api/games/g1': () => view,
    'GET /api/me': () => me(),
    'GET /api/me/submissions': () => [],
    'GET /api/games/g1/leaderboard': () => ({ teams: [], challenges: [] }),
    'PUT /api/me/team': () => {
      view = gameView({ teams: [{ ...red, players: [bob, ann] }, blue] })
      return me({ team_id: 't1' })
    },
  })
  renderApp(<App />, '/g/g1/team')
  expect(await screen.findByRole('heading', { name: 'Pick a team' })).toBeInTheDocument()
  expect(screen.getByText('Ann')).toBeInTheDocument()
  expect(screen.getByText('Nobody yet')).toBeInTheDocument()
  const send = screen.getByRole('button', { name: 'Pick a team' })
  expect(send).toBeDisabled()
  const option = screen.getByRole('button', { name: /^Red/ })
  await userEvent.click(option)
  expect(option).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Join Red' }))
  // Your first team: off to play.
  expect(await screen.findByText("You're in Red")).toBeInTheDocument()
  expect(
    await screen.findByRole('heading', { name: 'Store Showdown' }),
  ).toBeInTheDocument()
  expect(calls.find((c) => c.method === 'PUT')!.body).toEqual({ team_id: 't1' })
})

it('starts a new team, by the bar or the keyboard', async () => {
  const calls = mockApi({
    'GET /api/games/g1': () => gameView({ teams: [], unassigned: [ann] }),
    'GET /api/me': () => me(),
    'GET /api/me/submissions': () => [],
    'GET /api/games/g1/leaderboard': () => ({ teams: [], challenges: [] }),
    'POST /api/me/team': () =>
      jsonResponse({ detail: 'Another team already has that name.' }, { status: 409 }),
  })
  renderApp(<App />, '/g/g1/team')
  expect(
    await screen.findByText('No teams yet. Start the first one!'),
  ).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'New team' }))
  expect(screen.getByRole('button', { name: 'Name your team' })).toBeDisabled()
  const name = screen.getByLabelText('New team name')
  await userEvent.type(name, '{Enter}') // nothing to send yet
  expect(calls.some((c) => c.method === 'POST')).toBe(false)
  await userEvent.type(name, ' Meatballs {Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('already has that name')
  await userEvent.click(screen.getByRole('button', { name: 'Start Meatballs' }))
  await waitFor(() => expect(calls.filter((c) => c.method === 'POST')).toHaveLength(2))
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({ name: 'Meatballs' })
})

it('in a team: shows it, and switching stays on the screen', async () => {
  let view = gameView({ teams: [{ ...red, players: [bob, ann] }, blue] })
  mockApi({
    'GET /api/games/g1': () => view,
    'GET /api/me': () => me({ team_id: 't1' }),
    'PUT /api/me/team': () => {
      view = gameView({ teams: [red, { ...blue, players: [ann] }] })
      return me({ team_id: 't2' })
    },
  })
  renderApp(<App />, '/g/g1/team')
  expect(await screen.findByRole('heading', { name: 'Red' })).toBeInTheDocument()
  const pick = screen.getByRole('region', { name: 'Switch team' })
  expect(within(pick).queryByRole('button', { name: /^Red/ })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Pick a team to switch' })).toBeDisabled()
  await userEvent.click(within(pick).getByRole('button', { name: /^Blue/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Switch to Blue' }))
  expect(await screen.findByText('Switched to Blue')).toBeInTheDocument()
  expect(await screen.findByRole('heading', { name: 'Blue' })).toBeInTheDocument()
})

it('teams lock during a round; a player without one can still pick', async () => {
  mockApi({
    'GET /api/games/g1': () =>
      gameView({ teams: [{ ...red, players: [bob, ann] }], clock: playing }),
    'GET /api/me': () => me({ team_id: 't1', can_change_team: false }),
  })
  const { unmount } = renderApp(<App />, '/g/g1/team')
  expect(await screen.findByText(/locked while a round is on/)).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Switch team' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Pick a team/ })).not.toBeInTheDocument()
  unmount()

  mockApi({
    'GET /api/games/g1': () =>
      gameView({ teams: [red], unassigned: [ann], clock: playing }),
    'GET /api/me': () => me(),
  })
  renderApp(<App />, '/g/g1/team')
  expect(await screen.findByText(/A round is on/)).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Join a team' })).toBeInTheDocument()
})

it('shows the game code to bring friends and copies its link', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  mockApi({
    'GET /api/games/g1': () => gameView({ teams: [red], unassigned: [ann] }),
    'GET /api/me': () => me({ can_change_team: false }),
  })
  renderApp(<App />, '/g/g1/team')
  expect(await screen.findByText('K7QHPX')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Copy join link' }))
  expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/join/K7QHPX`)
})

it('Play nudges a player without a team to pick one', async () => {
  mockApi({
    'GET /api/games/g1': () => gameView({ unassigned: [ann], teams: [red] }),
    'GET /api/me/submissions': () => [],
    'GET /api/games/g1/leaderboard': () => ({ teams: [], challenges: [] }),
  })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText("You're not in a team yet")).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Pick a team' })).toHaveAttribute(
    'href',
    '/g/g1/team',
  )
})
