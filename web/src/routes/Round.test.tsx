import { screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App'
import { setSession } from '@/lib/session'
import { gameView, mockApi, renderApp } from '@/test/utils'

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1' }
const ch = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  type: 'quiz',
  kind: 'text',
  prompt: `Q ${id}`,
  ...over,
})
const rounds = [
  {
    id: 'r1',
    title: 'Warm-up',
    minutes: 10,
    double_points: true,
    challenges: [
      ch('q1'),
      ch('q2', { points: 3 }),
      ch('c3', { type: 'guess', kind: 'number' }),
      ch('c4', { type: 'first_correct', kind: 'photo' }),
    ],
  },
  { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
]
const teams = [
  { id: 't1', name: 'Red', color: '#f00', players: [{ id: 'p1', name: 'Ann' }] },
  { id: 't2', name: 'Blue', color: '#00f', players: [] },
]
const clock = (over: Record<string, unknown>) => ({
  ...gameView().clock,
  ...over,
})
const playing = clock({
  phase: 'playing',
  round_id: 'r1',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:10:00Z',
  next_round_id: 'r2',
})
const game = (c = playing) => gameView({ rounds, teams, clock: c })
const board = {
  teams: [],
  challenges: [
    {
      challenge_id: 'q1',
      answers: [
        { team_id: 't1', result: 'correct', points: 2 },
        { team_id: 't2', result: 'incorrect', points: 0 },
      ],
    },
    { challenge_id: 'q2', answers: [{ team_id: 't2', result: 'correct', points: 6 }] },
  ],
}
const mine = {
  id: 's1',
  challenge_id: 'q1',
  answer: 'x',
  player_id: 'p1',
  player_name: 'Ann',
  result: 'correct',
  points: 2,
  created_at: '2026-01-01T12:01:00Z',
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

it('refuses a round that has not started', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/r/r2')
  expect(await screen.findByRole('alert')).toHaveTextContent("hasn't started yet")
})

it('refuses an unknown round', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/r/nope')
  expect(await screen.findByRole('alert')).toHaveTextContent('no such round')
})

it('lists challenges with icons, your badges and the other teams', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => board,
    'GET /api/me/submissions': () => [mine],
  })
  renderApp(<App />, '/g/g1/r/r1')
  expect(await screen.findByRole('link', { name: 'Back to Rounds' })).toHaveAttribute(
    'href',
    '/g/g1',
  )
  expect(await screen.findByRole('timer')).toBeInTheDocument()
  expect(await screen.findByText('Your team: 1 of 4 done')).toBeInTheDocument()
  const card = (text: string) => screen.getByRole('link', { name: new RegExp(text) })
  expect(within(card('Q q1')).getByText('✓ Correct +2')).toBeInTheDocument()
  expect(card('Q q1').firstElementChild).toHaveClass('opacity-70')
  expect(card('Q q2').firstElementChild).not.toHaveClass('opacity-70')
  // Chips only for other teams that got it right: Blue was wrong on q1, right on q2.
  expect(within(card('Q q1')).queryByLabelText(/Blue/)).not.toBeInTheDocument()
  expect(within(card('Q q1')).queryByLabelText(/Red/)).not.toBeInTheDocument()
  expect(within(card('Q q2')).getByLabelText('Blue did it')).toBeInTheDocument()
  expect(within(card('Q q2')).getByText('6 pts')).toBeInTheDocument()
  expect(within(card('Q q2')).getByText('x2')).toBeInTheDocument()
  expect(within(card('Q q2')).queryByText('Open')).not.toBeInTheDocument()
  expect(
    within(card('Q c3')).getByRole('img', { name: 'Number challenge' }),
  ).toBeVisible()
  expect(within(card('Q c3')).queryByText('Soon')).not.toBeInTheDocument()
  // Numbered in round order so teams can say "number 3"; stubs aren't dimmed in a live round.
  expect(within(card('Q q1')).getByLabelText('Challenge 1')).toHaveTextContent('1')
  expect(within(card('Q c3')).getByLabelText('Challenge 3')).toBeInTheDocument()
  expect(within(card('Q c3')).getByText('20 pts').parentElement).not.toHaveClass(
    'opacity-60',
  )
  expect(within(card('Q c4')).getByRole('img', { name: 'Photo challenge' })).toBeVisible()
  expect(card('Q q2')).toHaveAttribute('href', '/g/g1/c/q2')
})

it('reviews a finished round as Done and closed', async () => {
  mockApi({
    'GET /api/games/g1': () => game(clock({ phase: 'finished', next_round_id: null })),
  })
  renderApp(<App />, '/g/g1/r/r1')
  expect(await screen.findByText('Done')).toBeInTheDocument()
  expect(screen.queryByRole('timer')).not.toBeInTheDocument()
  expect(screen.queryByText('Closed')).not.toBeInTheDocument()
  expect(screen.getAllByText(/\d pts?$/)[0]!.parentElement).toHaveClass('opacity-60')
  expect(screen.queryByText(/Your team/)).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See the answers' })).toHaveAttribute(
    'href',
    '/g/g1/results#round-r1',
  )
})

it('badges checking and host-check answers on the cards', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => board,
    'GET /api/me/submissions': () => [
      { ...mine, result: 'checking', points: 0 },
      { ...mine, id: 's2', challenge_id: 'q2', result: 'review', points: 0 },
    ],
  })
  renderApp(<App />, '/g/g1/r/r1')
  const card = async (text: string) =>
    within(await screen.findByRole('link', { name: new RegExp(text) }))
  expect((await card('Q q1')).getByText('Checking…')).toBeInTheDocument()
  expect((await card('Q q2')).getByText('Host check')).toBeInTheDocument()
  expect(screen.getByText('Your team: 2 of 4 done')).toBeInTheDocument()
  expect(screen.queryByText(/✓|✗/)).not.toBeInTheDocument()
})

it('marks who got a race first: your card, or the team that beat you to it', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [],
      challenges: [
        {
          challenge_id: 'q1',
          answers: [{ team_id: 't1', result: 'correct', points: 2, first: true }],
        },
        {
          challenge_id: 'q2',
          answers: [{ team_id: 't2', result: 'correct', points: 6, first: true }],
        },
      ],
    }),
    'GET /api/me/submissions': () => [mine],
  })
  renderApp(<App />, '/g/g1/r/r1')
  const card = (text: string) => screen.getByRole('link', { name: new RegExp(text) })
  expect(
    await within(await screen.findByRole('link', { name: /Q q1/ })).findByText('First!'),
  ).toBeInTheDocument()
  const blue = within(card('Q q2')).getByLabelText('Blue did it first')
  expect(blue).toHaveTextContent('BlueFirst!')
})
