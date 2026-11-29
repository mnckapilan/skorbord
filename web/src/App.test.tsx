import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'
import { setAdminToken, setSession, getSession, getAdminToken } from '@/lib/session'
import { gameView, jsonResponse, mockApi, renderApp } from '@/test/utils'

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

const joinInfo = { game_id: 'g1', game_title: 'Store Showdown', phase: 'lobby' }

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1' }

it('Home offers to join or create a game', () => {
  renderApp(<App />)
  expect(screen.getByRole('heading', { name: 'Skorbord' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Join a game' })).toHaveAttribute(
    'href',
    '/join',
  )
  expect(screen.getByRole('link', { name: 'Create a game' })).toHaveAttribute(
    'href',
    '/new',
  )
  expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument()
})

it('join with a code: a pasted link or a bare code opens that game', async () => {
  mockApi({ 'GET /api/join/abc': () => joinInfo })
  renderApp(<App />, '/join')
  const find = screen.getByRole('button', { name: 'Find the game' })
  expect(find).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Game code'), ' https://x.app/join/abc?x=1 ')
  await userEvent.click(find)
  expect(
    await screen.findByRole('heading', { name: 'Join the game' }),
  ).toBeInTheDocument()
  expect(screen.getByText('Store Showdown')).toBeInTheDocument()
})

it('create and join-with-code lead back home', async () => {
  renderApp(<App />, '/new')
  await userEvent.click(screen.getByRole('link', { name: 'Back to Home' }))
  await userEvent.click(screen.getByRole('link', { name: 'Join a game' }))
  await userEvent.click(screen.getByRole('link', { name: 'Back to Home' }))
  expect(screen.getByRole('link', { name: 'Create a game' })).toBeInTheDocument()
})

const me = {
  player_id: 'p1',
  name: 'Ann',
  game_id: 'g1',
  team_id: 't1',
  join_code: 'K7QHPX',
  can_change_team: true,
}

it('Home offers to continue the game this phone joined', async () => {
  setSession(session)
  mockApi({ 'GET /api/games/g1': () => gameView(), 'GET /api/me': () => me })
  renderApp(<App />)
  expect(
    await screen.findByRole('heading', { name: 'Store Showdown' }),
  ).toBeInTheDocument()
  expect(screen.getByText("You're Ann in Red")).toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Continue' }))
  expect(await screen.findByRole('link', { name: 'Team' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Continue' })).not.toBeInTheDocument()
})

it('Home still offers to continue while the server is out of reach', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => jsonResponse({}, { status: 500 }),
    'GET /api/me': () => jsonResponse({}, { status: 500 }),
  })
  renderApp(<App />)
  expect(await screen.findByRole('heading', { name: 'Your game' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Continue' })).toHaveAttribute('href', '/g/g1')
})

it('Home forgets a game that was deleted', async () => {
  setSession(session)
  mockApi({ 'GET /api/me': () => jsonResponse({}, { status: 401 }) })
  renderApp(<App />)
  await waitFor(() => expect(getSession()).toBeNull())
  expect(screen.queryByRole('link', { name: 'Continue' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Join a game' })).toBeInTheDocument()
})

it('Home drops admin games that no longer exist', async () => {
  setAdminToken('gone', 'atok')
  mockApi({})
  renderApp(<App />)
  await waitFor(() => expect(getAdminToken('gone')).toBeNull())
  expect(screen.queryByRole('heading', { name: 'Your games' })).not.toBeInTheDocument()
})

it('a link to a deleted game says so, forgets it and leads home', async () => {
  setSession(session)
  setAdminToken('g1', 'atok')
  mockApi({})
  renderApp(<App />, '/g/g1/board')
  expect(
    await screen.findByRole('heading', { name: 'Game not found' }),
  ).toBeInTheDocument()
  expect(getSession()).toBeNull()
  expect(getAdminToken('g1')).toBeNull()
  expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Go home' }))
  expect(screen.getByRole('link', { name: 'Join a game' })).toBeInTheDocument()
})

it("a deleted game doesn't touch the session for another game", async () => {
  setSession({ ...session, gameId: 'g2' })
  mockApi({})
  renderApp(<App />, '/g/g1')
  expect(
    await screen.findByRole('heading', { name: 'Game not found' }),
  ).toBeInTheDocument()
  expect(getSession()?.gameId).toBe('g2')
})

it('Home lists games you admin', async () => {
  setAdminToken('g1', 'atok')
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />)
  expect(await screen.findByRole('link', { name: 'Store Showdown' })).toHaveAttribute(
    'href',
    '/g/g1/admin',
  )
})

it('create flow: posts the title, stores the admin token, opens admin', async () => {
  const calls = mockApi({
    'POST /api/games': () => ({ game_id: 'g1', admin_token: 'atok' }),
    'GET /api/games/g1': () => gameView(),
    'GET /api/games/g1/admin': () => ({ join_code: 'K7QHPX', teams: [], unassigned: [] }),
  })
  renderApp(<App />, '/new')
  await userEvent.type(screen.getByLabelText('Game title'), '  My Game ')
  await userEvent.click(screen.getByRole('button', { name: 'Create game' }))
  expect(await screen.findByRole('heading', { name: 'Admin' })).toBeInTheDocument()
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({ title: 'My Game' })
  expect(getAdminToken('g1')).toBe('atok')
})

it('create flow needs a title and shows errors', async () => {
  const calls = mockApi({
    'POST /api/games': () => jsonResponse({ detail: 'Boom.' }, { status: 500 }),
  })
  renderApp(<App />, '/new')
  const create = screen.getByRole('button', { name: 'Create game' })
  expect(create).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Game title'), '   ')
  expect(create).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Game title'), 'Quiz')
  await userEvent.click(create)
  expect(await screen.findByRole('alert')).toHaveTextContent('Boom.')
  expect(calls[0]!.body).toEqual({ title: 'Quiz' })
})

it('join flow: stores the session, then you pick a team', async () => {
  const calls = mockApi({
    'GET /api/join/abc': () => joinInfo,
    'POST /api/join/abc': () => ({
      token: 'ptok',
      player_id: 'p1',
      game_id: 'g1',
      team_id: null,
    }),
    'GET /api/games/g1': () =>
      gameView({ teams: [], unassigned: [{ id: 'p1', name: 'Ann' }] }),
    'GET /api/me': () => ({
      player_id: 'p1',
      name: 'Ann',
      game_id: 'g1',
      team_id: null,
      join_code: 'K7QHPX',
      can_change_team: true,
    }),
  })
  renderApp(<App />, '/join/abc')
  expect(await screen.findByText('Store Showdown')).toBeInTheDocument()
  const join = screen.getByRole('button', { name: 'Join' })
  expect(join).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Your name'), ' Ann ')
  await userEvent.click(join)
  // A welcome card, then the team picker.
  expect(await screen.findByText('Welcome to Store Showdown')).toBeInTheDocument()
  expect(
    await screen.findByRole('heading', { name: 'Pick a team' }, { timeout: 3000 }),
  ).toBeInTheDocument()
  expect(calls.find((c) => c.method === 'POST')!.body).toEqual({
    name: 'Ann',
    request_id: expect.stringMatching(/^[0-9a-f]{32}$/) as unknown,
  })
  expect(getSession()).toEqual(session)
})

it('join flow shows the 409 name-taken detail', async () => {
  mockApi({
    'GET /api/join/abc': () => joinInfo,
    'POST /api/join/abc': () =>
      jsonResponse(
        { detail: 'That name is already taken in this game. Pick another.' },
        { status: 409 },
      ),
  })
  renderApp(<App />, '/join/abc')
  await userEvent.type(await screen.findByLabelText('Your name'), 'Ann')
  await userEvent.click(screen.getByRole('button', { name: 'Join' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('already taken')
  expect(getSession()).toBeNull()
})

it('join with a dead link says the code is not recognised', async () => {
  mockApi({})
  renderApp(<App />, '/join/nope')
  expect(await screen.findByRole('alert')).toHaveTextContent("can't find a game")
  expect(screen.getByRole('heading', { name: 'Code not recognised' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Type the code' })).toHaveAttribute(
    'href',
    '/join',
  )
})

it('join with a link that fails to load says so', async () => {
  mockApi({ 'GET /api/join/abc': () => new Response('x', { status: 503 }) })
  renderApp(<App />, '/join/abc')
  expect(await screen.findByRole('heading', { name: 'Link problem' })).toBeInTheDocument()
})

it('join with a code: an unknown code is explained on the spot', async () => {
  mockApi({})
  renderApp(<App />, '/join')
  const input = screen.getByLabelText('Game code')
  await userEvent.type(input, 'typo')
  await userEvent.click(screen.getByRole('button', { name: 'Find the game' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    "can't find a game with that code",
  )
  expect(input).toHaveAttribute('aria-invalid', 'true')
  await userEvent.type(input, 'x')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('join offers to continue when already in that game', async () => {
  setSession(session)
  mockApi({ 'GET /api/join/abc': () => joinInfo })
  renderApp(<App />, '/join/abc')
  expect(await screen.findByRole('link', { name: 'Continue' })).toHaveAttribute(
    'href',
    '/g/g1',
  )
  expect(screen.queryByLabelText('Your name')).not.toBeInTheDocument()
})

it('Play shows phases', async () => {
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText('Waiting for the host to start')).toBeInTheDocument()
})

it('Play shows break and error states', async () => {
  const clock = {
    phase: 'break',
    round_id: 'r1',
    round_started_at: null,
    deadline: null,
    next_round_id: 'r2',
    server_now: '2026-01-01T12:00:00Z',
  }
  mockApi({ 'GET /api/games/g1': () => gameView({ clock }) })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByText(/Break\. Next up: Finale/)).toBeInTheDocument()
})

it('Play shows an error state', async () => {
  mockApi({ 'GET /api/games/g1': () => new Response('x', { status: 503 }) })
  renderApp(<App />, '/g/g1')
  expect(await screen.findByRole('alert')).toHaveTextContent('503')
})

it('Board lists teams and Team shows your roster', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => gameView(),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [{ team_id: 't1', name: 'Red', color: '#ff0000', points: 4, rank: 1 }],
      challenges: [],
    }),
    'GET /api/me': () => ({ player_id: 'p1', name: 'Ann', game_id: 'g1', team_id: 't1' }),
  })
  renderApp(<App />, '/g/g1/board')
  expect(await screen.findByText('Red (you)')).toBeInTheDocument()
  expect(screen.getByText('Ann')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Team' }))
  expect(await screen.findByText('Playing as Ann')).toBeInTheDocument()
  await waitFor(() =>
    expect(screen.getByRole('heading', { name: 'Red' })).toBeInTheDocument(),
  )
})

it('Team without a session explains how to join', () => {
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />, '/g/g1/team')
  expect(screen.getByText(/ask your host for its code/i)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Join with a code' })).toHaveAttribute(
    'href',
    '/join',
  )
})

it('Team clears the session when the server no longer knows you', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => gameView(),
    'GET /api/me': () => jsonResponse({ detail: 'Invalid token.' }, { status: 401 }),
  })
  renderApp(<App />, '/g/g1/team')
  expect(await screen.findByRole('alert')).toHaveTextContent('removed')
  expect(getSession()).toBeNull()
})

// TabBar visibility rules

const nav = () => screen.queryByRole('navigation', { name: 'Main' })
const tabNames = () => Array.from(nav()!.querySelectorAll('a')).map((a) => a.textContent)

it('TabBar is hidden outside /g/:gameId', () => {
  mockApi({})
  renderApp(<App />, '/new')
  expect(nav()).not.toBeInTheDocument()
})

it('TabBar shows only Play and Board to a visitor', async () => {
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />, '/g/g1')
  await screen.findByRole('heading', { name: 'Store Showdown' })
  expect(tabNames()).toEqual(['Play', 'Board'])
  expect(screen.getByRole('link', { name: 'Board' })).toHaveAttribute(
    'href',
    '/g/g1/board',
  )
})

it('TabBar adds Team for players of this game only', async () => {
  setSession({ ...session, gameId: 'other' })
  mockApi({ 'GET /api/games/g1': () => gameView() })
  const { unmount } = renderApp(<App />, '/g/g1')
  await screen.findByRole('heading', { name: 'Store Showdown' })
  expect(tabNames()).toEqual(['Play', 'Board'])
  unmount()

  setSession(session)
  renderApp(<App />, '/g/g1')
  await screen.findByRole('heading', { name: 'Store Showdown' })
  expect(tabNames()).toEqual(['Play', 'Team', 'Board'])
})

it('TabBar adds Admin when you hold this game admin token', async () => {
  setAdminToken('g1', 'atok')
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />, '/g/g1')
  await screen.findByRole('heading', { name: 'Store Showdown' })
  expect(tabNames()).toEqual(['Play', 'Board', 'Admin'])
})

it('hides the tabs inside a round and shows your score in the top bar instead', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => gameView(),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [{ team_id: 't1', name: 'Red', color: '#ff0000', points: 7, rank: 2 }],
      challenges: [],
    }),
    'GET /api/me/submissions': () => [],
  })
  renderApp(<App />, '/g/g1/r/r1')
  const score = await screen.findByRole('link', {
    name: 'Board: your team is 2nd with 7 points',
  })
  expect(score).toHaveAttribute('href', '/g/g1/board')
  expect(nav()).not.toBeInTheDocument()
})

it('top bar: hidden on Play until a round is live', async () => {
  mockApi({ 'GET /api/games/g1': () => gameView() })
  renderApp(<App />, '/g/g1')
  await screen.findByRole('heading', { name: 'Store Showdown' })
  expect(screen.queryByRole('banner')).not.toBeInTheDocument()
})
