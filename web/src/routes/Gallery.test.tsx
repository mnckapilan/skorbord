import { screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { gameView, jsonResponse, mockApi, renderApp } from '@/test/utils'

afterEach(() => vi.restoreAllMocks())

const finished = {
  phase: 'finished',
  round_id: null,
  round_started_at: null,
  deadline: null,
  next_round_id: null,
  server_now: '2026-01-01T13:00:00Z',
}
const game = (clock: Record<string, unknown> = finished) =>
  gameView({
    rounds: [
      {
        id: 'r1',
        title: 'Warm-up',
        minutes: 10,
        double_points: false,
        challenges: [
          { id: 'q1', type: 'quiz', kind: 'text', prompt: 'Q?' },
          { id: 'p1', type: 'first_correct', kind: 'photo', prompt: 'Snap a hat' },
        ],
      },
    ],
    teams: [
      { id: 't1', name: 'Red', color: '#f00', players: [{ id: 'p1', name: 'Ann' }] },
      { id: 't2', name: 'Blue', color: '#00f', players: [] },
    ],
    clock: { ...gameView().clock, ...clock },
  })

it('stays closed until the game is over, without asking the server', async () => {
  const calls = mockApi({ 'GET /api/games/g1': () => game({ phase: 'playing' }) })
  renderApp(<App />, '/g/g1/gallery')
  expect(
    await screen.findByText('The gallery opens when the game is over.'),
  ).toBeInTheDocument()
  expect(calls.some((c) => c.url.endsWith('/gallery'))).toBe(false)
})

it('shows every photo by challenge once the game is over', async () => {
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/gallery': () => ({
      challenges: [
        {
          challenge_id: 'p1',
          photos: [
            {
              submission_id: 's1',
              team_id: 't1',
              photo_url: '/photos/a.jpg',
              photo_urls: ['/photos/a.jpg'],
              counted: true,
            },
            {
              submission_id: 's2',
              team_id: 'gone',
              photo_url: '/photos/b.jpg',
              photo_urls: ['/photos/b.jpg', '/photos/b2.jpg'],
              counted: false,
            },
          ],
        },
        { challenge_id: 'old', photos: [] },
      ],
    }),
  })
  renderApp(<App />, '/g/g1/gallery')
  const section = await screen.findByRole('region', { name: 'Snap a hat' })
  expect(screen.getByRole('img', { name: 'From a team (photo 2)' })).toHaveAttribute(
    'src',
    '/photos/b2.jpg',
  )
  expect(within(section).getByRole('heading')).toHaveTextContent(
    'Warm-up · 2. Snap a hat',
  )
  expect(within(section).getByRole('img', { name: 'From Red' })).toHaveAttribute(
    'src',
    '/photos/a.jpg',
  )
  expect(
    within(section).getByRole('img', { name: 'From a team (photo 1)' }),
  ).toBeInTheDocument()
  expect(within(section).getAllByText("Didn't count")).toHaveLength(1)
  expect(screen.getByRole('heading', { name: 'old' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to Results' })).toHaveAttribute(
    'href',
    '/g/g1/results',
  )
})

it('says when there were no photos', async () => {
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/gallery': () => ({ challenges: [] }),
  })
  renderApp(<App />, '/g/g1/gallery')
  expect(await screen.findByText('No photos this game.')).toBeInTheDocument()
})

it('shows errors', async () => {
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/gallery': () =>
      jsonResponse(
        { detail: 'The gallery opens when the game is over.' },
        { status: 403 },
      ),
  })
  renderApp(<App />, '/g/g1/gallery')
  expect(await screen.findByRole('alert')).toHaveTextContent('The gallery opens')
})

it('shows a game error', async () => {
  mockApi({
    'GET /api/games/g1': () => jsonResponse({ detail: 'Boom.' }, { status: 500 }),
  })
  renderApp(<App />, '/g/g1/gallery')
  expect(await screen.findByRole('alert')).toHaveTextContent('Boom.')
})
