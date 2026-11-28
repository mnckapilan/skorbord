import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ApiError, type Clock, NetworkError } from '@/lib/api'
import { renderApp } from '@/test/utils'
import { SendStatus, WARN_SECONDS } from './SendStatus'

/** A running round with `seconds` left, as the server would report it now. */
function clockWith(seconds: number): Clock {
  const now = Date.now()
  return {
    phase: 'playing',
    round_id: 'r1',
    round_started_at: new Date(now - 60_000).toISOString(),
    deadline: new Date(now + seconds * 1000).toISOString(),
    next_round_id: null,
    server_now: new Date(now).toISOString(),
  }
}

const idle = { isPaused: false, error: null }
const round = (seconds: number) => ({ gameId: 'g1', clock: clockWith(seconds) })

it('shows nothing while a send is fine', () => {
  renderApp(<SendStatus send={idle} what="answer" round={round(30)} />)
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('says a waiting send goes by itself once back online', () => {
  renderApp(<SendStatus send={{ isPaused: true, error: null }} what="photo" />)
  expect(screen.getByRole('status')).toHaveTextContent(
    "No connection. Your photo will send by itself when you're back online.",
  )
})

it('warns when a stuck send is running out of time', () => {
  renderApp(
    <SendStatus send={{ isPaused: true, error: null }} what="answer" round={round(90)} />,
  )
  expect(screen.getByRole('alert')).toHaveTextContent(
    'Only 1:30 left. Find better signal: it only counts once it reaches us.',
  )
})

it("says when time's up for a failed send", () => {
  renderApp(
    <SendStatus
      send={{ isPaused: false, error: new NetworkError('offline') }}
      what="answer"
      round={round(0)}
    />,
  )
  const alerts = screen.getAllByRole('alert')
  expect(alerts[0]).toHaveTextContent("can't tell whether your answer got through")
  expect(alerts[1]).toHaveTextContent(
    "Time's up. If it hasn't reached us yet, it won't count.",
  )
})

it('does not warn with plenty of time left, or for a server error', () => {
  const { unmount } = renderApp(
    <SendStatus
      send={{ isPaused: true, error: null }}
      what="answer"
      round={round(WARN_SECONDS + 60)}
    />,
  )
  expect(screen.queryByRole('alert')).toBeNull()
  unmount()
  renderApp(
    <SendStatus
      send={{ isPaused: false, error: new ApiError(409, '', '/x', 'Locked.') }}
      what="answer"
      round={round(30)}
    />,
  )
  expect(screen.getByRole('alert')).toHaveTextContent('Locked.')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
})
