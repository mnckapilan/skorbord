import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { clearSession, setSession } from '@/lib/session'
import { board, recap, recapGame } from '@/test/recap'
import { jsonResponse, mockApi, renderApp } from '@/test/utils'

afterEach(() => {
  vi.restoreAllMocks()
  clearSession()
})

const api = (over: Record<string, () => unknown> = {}) =>
  mockApi({
    'GET /api/games/g1': () => recapGame(),
    'GET /api/games/g1/leaderboard': () => board(),
    'GET /api/games/g1/recap': () => recap(),
    ...over,
  })

const card = (prompt: string) => screen.getByRole('button', { name: new RegExp(prompt) })

it('crowns the winner, shows where the points came from and hands out awards', async () => {
  api()
  renderApp(<App />, '/g/g1/results')
  expect(await screen.findByRole('heading', { name: 'Red wins!' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Final results')
  const podium = screen.getByRole('region', { name: 'Final standings' })
  expect(
    within(podium)
      .getAllByRole('listitem')
      .map((li) => li.getAttribute('aria-label')),
  ).toEqual(['2nd: Green, 3 pts', '1st: Red, 10 pts', '3rd: Blue, 2 pts'])

  const table = screen.getByRole('table')
  expect(
    within(table)
      .getAllByRole('row')
      .map((r) => r.textContent),
  ).toEqual(['TeamWarm-upHintsHostTotal', 'Red100010', 'Green10+23', 'Blue3−102'])
  expect(screen.getByRole('list', { name: 'Points from the host' })).toHaveTextContent(
    '+2Green: Best selfie',
  )
  expect(
    screen.getByRole('listitem', { name: 'Most valuable player: Ann (Red)' }),
  ).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See all the photos' })).toHaveAttribute(
    'href',
    '/g/g1/gallery',
  )
})

it('reveals each answer on its card and every team’s entry when opened', async () => {
  api()
  renderApp(<App />, '/g/g1/results')
  const city = await waitFor(() => card('Which city'))
  expect(city).toHaveAttribute('aria-expanded', 'false')
  expect(within(city).getByText('Gothenburg')).toBeInTheDocument()
  // A guess: the answer, its catalogue item, and who won.
  const guess = card('How many')
  expect(within(guess).getByText('BILLY Bookcase · £55.00')).toBeInTheDocument()
  expect(within(guess).getByLabelText('Closest: Blue, 3 points')).toBeInTheDocument()

  await userEvent.click(city)
  expect(city).toHaveAttribute('aria-expanded', 'true')
  const entries = screen.getByRole('list', { name: "Every team's answer" })
  const rows = within(entries).getAllByRole('listitem')
  expect(rows.map((r) => r.textContent)).toEqual([
    'Red✓ Correct +1“Gothenburg”By Ann Changed 2×',
    'Blue✗ Wrong“Stockholm”By Bo Took the hint',
    'GreenNo answer',
  ])
  expect(screen.getByText('In Sweden')).toBeInTheDocument()

  await userEvent.click(city)
  expect(city).toHaveAttribute('aria-expanded', 'false')
  expect(
    screen.queryByRole('list', { name: "Every team's answer" }),
  ).not.toBeInTheDocument()
})

it('opens all, shows guesses, savings and races, and photos full screen', async () => {
  api()
  renderApp(<App />, '/g/g1/results')
  await userEvent.click(await screen.findByRole('button', { name: 'Open all' }))
  expect(screen.getAllByRole('list', { name: "Every team's answer" })).toHaveLength(4)
  expect(screen.getByText('Spot on')).toBeInTheDocument()
  expect(screen.getByText('Off by 20')).toBeInTheDocument()
  expect(screen.getByText('Saves £300.00')).toBeInTheDocument()
  expect(screen.getByText('SEGERÖN Table · £415.00')).toBeInTheDocument()
  expect(screen.getAllByText('First')).toHaveLength(1)

  await userEvent.click(screen.getByRole('button', { name: "Open Red's photo 2" }))
  const viewer = screen.getByRole('dialog', { name: 'Red · Challenge 3' })
  expect(
    within(viewer)
      .getAllByRole('img')
      .map((i) => i.getAttribute('src')),
  ).toEqual(['/photos/a.jpg', '/photos/b.jpg'])
  expect(within(viewer).getByText('Price tag')).toBeInTheDocument()
  expect(within(viewer).getByText('Proof')).toBeInTheDocument()
  expect(within(viewer).getByRole('button', { name: 'Close photos' })).toHaveFocus()
  expect(document.body.style.overflow).toBe('hidden')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(document.body.style.overflow).toBe('')

  await userEvent.click(screen.getByRole('button', { name: "Open Red's photo" }))
  await userEvent.click(screen.getByRole('button', { name: 'Close photos' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Close all' }))
  expect(
    screen.queryByRole('list', { name: "Every team's answer" }),
  ).not.toBeInTheDocument()
})

it('focuses your team by default; pick another or everyone', async () => {
  setSession({ token: 'tok', gameId: 'g1', playerId: 'p2', teamId: 't2' })
  api({ 'GET /api/me/submissions': () => [] })
  renderApp(<App />, '/g/g1/results')
  const focus = await screen.findByRole('group', { name: 'Show results for' })
  expect(within(focus).getByRole('button', { name: 'Blue (you)' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  // Blue's result on each closed card, and its round total.
  expect(within(card('Which city')).getByText('✗ Wrong')).toBeInTheDocument()
  expect(within(card('Biggest saving')).getByText('No answer')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Warm-up' })).toHaveTextContent(
    'Warm-up3 pts',
  )

  await userEvent.click(within(focus).getByRole('button', { name: 'Green' }))
  expect(screen.getByRole('region', { name: 'Warm-up' })).toHaveTextContent('Warm-up1 pt')
  await userEvent.click(card('Snap a hat'))
  expect(
    screen
      .getByRole('list', { name: "Every team's answer" })
      .querySelector('[aria-current]'),
  ).toHaveTextContent('Green')
  await userEvent.click(within(focus).getByRole('button', { name: 'Everyone' }))
  expect(within(card('Which city')).queryByText('✗ Wrong')).not.toBeInTheDocument()
})

it('shows the answers so far during a break, without a podium or awards', async () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  api({
    'GET /api/games/g1': () =>
      recapGame({ phase: 'break', round_id: 'r1', next_round_id: 'r2' }),
    'GET /api/games/g1/recap': () => recap({ photos: false, adjustments: [] }),
  })
  renderApp(<App />, '/g/g1/results#round-r1')
  expect(await screen.findByText('So far')).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Results')
  expect(screen.getByRole('table')).toBeInTheDocument()
  expect(
    screen.queryByRole('region', { name: 'Final standings' }),
  ).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Awards' })).not.toBeInTheDocument()
  expect(
    screen.queryByRole('link', { name: 'See all the photos' }),
  ).not.toBeInTheDocument()
  await waitFor(() => expect(scroll).toHaveBeenCalled())
  expect(screen.getByRole('link', { name: 'Back to Play' })).toHaveAttribute(
    'href',
    '/g/g1',
  )
})

it('only lists the answers while a round runs, and waits when nothing is over', async () => {
  api({
    'GET /api/games/g1': () =>
      recapGame({ phase: 'playing', round_id: 'r2', next_round_id: null }),
  })
  renderApp(<App />, '/g/g1/results')
  expect(await screen.findByRole('region', { name: 'Warm-up' })).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

it('says when no round is over yet', async () => {
  api({
    'GET /api/games/g1': () => recapGame({ phase: 'lobby', round_id: null }),
    'GET /api/games/g1/recap': () => ({ rounds: [], adjustments: [], photos: false }),
  })
  renderApp(<App />, '/g/g1/results')
  expect(
    await screen.findByText('The answers show up here when a round ends.'),
  ).toBeInTheDocument()
})

it('shows an error when the results fail', async () => {
  api({
    'GET /api/games/g1/recap': () => jsonResponse({ detail: 'Boom' }, { status: 500 }),
  })
  renderApp(<App />, '/g/g1/results')
  expect(await screen.findByText('Boom')).toBeInTheDocument()
})
