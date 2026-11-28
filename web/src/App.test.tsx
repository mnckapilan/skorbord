import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'
import { jsonResponse, renderApp } from '@/test/utils'

const game = {
  title: 'Store Showdown',
  teams: [{ id: 't1', name: 'Red', color: '#f00' }],
  rounds: [
    { id: 'r1', title: 'Warm-up', minutes: 10, double_points: true, challenges: [] },
  ],
}

beforeEach(() => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(game))
})
afterEach(() => vi.restoreAllMocks())

it('renders the tab bar', () => {
  renderApp(<App />)
  const nav = screen.getByRole('navigation', { name: 'Main' })
  expect(nav).toHaveTextContent('Play')
  expect(screen.getByRole('link', { name: 'Board' })).toHaveAttribute('href', '/board')
  expect(screen.getByRole('link', { name: 'Team' })).toHaveAttribute('href', '/team')
})

it('Play screen shows game title and rounds from /api/game', async () => {
  renderApp(<App />)
  expect(
    await screen.findByRole('heading', { name: 'Store Showdown' }),
  ).toBeInTheDocument()
  expect(screen.getByText('Warm-up')).toBeInTheDocument()
  expect(screen.getByText('Double points')).toBeInTheDocument()
})

it('Play screen shows an error state', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('x', { status: 503 }))
  renderApp(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('503')
})

it('navigates between tabs', async () => {
  renderApp(<App />)
  await userEvent.click(screen.getByRole('link', { name: 'Board' }))
  expect(screen.getByRole('heading', { name: 'Board' })).toBeInTheDocument()
})
