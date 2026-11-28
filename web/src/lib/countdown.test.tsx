import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { Countdown } from '@/components/Countdown'
import { renderApp } from '@/test/utils'
import { formatClock } from './countdown'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

const clock = (deadline: string, serverNow: string) => ({
  phase: 'playing' as const,
  round_id: 'r1',
  round_started_at: null,
  deadline,
  next_round_id: null,
  server_now: serverNow,
})

it('formats mm:ss', () => {
  expect(formatClock(125)).toBe('2:05')
  expect(formatClock(0)).toBe('0:00')
})

it('corrects for clock skew using server_now and ticks down', () => {
  // The phone thinks it is 10:00:00; the server says 10:05:00 (phone 5 minutes behind).
  vi.setSystemTime(new Date('2026-01-01T10:00:00Z'))
  renderApp(
    <Countdown
      gameId="g1"
      clock={clock('2026-01-01T10:06:30Z', '2026-01-01T10:05:00Z')}
    />,
  )
  expect(screen.getByRole('timer')).toHaveTextContent('1:30')
  act(() => void vi.advanceTimersByTime(1000))
  expect(screen.getByRole('timer')).toHaveTextContent('1:29')
})

it('invalidates the game query once at zero', () => {
  vi.setSystemTime(new Date('2026-01-01T10:00:00Z'))
  const { queryClient } = renderApp(
    <Countdown
      gameId="g1"
      clock={clock('2026-01-01T10:00:02Z', '2026-01-01T10:00:00Z')}
    />,
  )
  const spy = vi.spyOn(queryClient, 'invalidateQueries')
  act(() => void vi.advanceTimersByTime(5000))
  expect(screen.getByRole('timer')).toHaveTextContent('0:00')
  expect(spy).toHaveBeenCalledTimes(1)
  expect(spy).toHaveBeenCalledWith() // everything: the clock and results revealed at the end
})

it('renders nothing without a deadline', () => {
  const c = { ...clock('', '2026-01-01T10:00:00Z'), deadline: null }
  renderApp(<Countdown gameId="g1" clock={c} />)
  expect(screen.queryByRole('timer')).not.toBeInTheDocument()
})

it('does not regain time when a cached clock is shown later', () => {
  vi.setSystemTime(new Date('2026-01-01T10:00:20Z')) // user comes back 20s after the fetch
  const c = clock('2026-01-01T10:01:00Z', '2026-01-01T10:00:00Z')
  const queryClient = new QueryClient()
  queryClient.setQueryData(
    ['game', 'g1'],
    { clock: c },
    {
      updatedAt: Date.parse('2026-01-01T10:00:00Z'),
    },
  )
  render(
    <QueryClientProvider client={queryClient}>
      <Countdown gameId="g1" clock={c} />
    </QueryClientProvider>,
  )
  expect(screen.getByRole('timer')).toHaveTextContent('0:40')
})
