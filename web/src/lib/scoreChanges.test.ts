import { act, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { TeamScore } from './api'
import { useScoreChanges } from './scoreChanges'

const team = (id: string, points: number, rank: number): TeamScore => ({
  team_id: id,
  name: id,
  color: '#fff',
  points,
  rank,
  hint_points: 0,
  adjust_points: 0,
})

afterEach(() => vi.useRealTimers())

it('reports points and places moved since the last board, for a few seconds', () => {
  vi.useFakeTimers()
  const first: TeamScore[] | undefined = [team('a', 5, 1), team('b', 3, 2)]
  const { result, rerender } = renderHook(({ teams }) => useScoreChanges(teams), {
    initialProps: { teams: first },
  })
  expect(result.current).toEqual({})
  rerender({ teams: [team('b', 8, 1), team('a', 5, 2), team('c', 0, 3)] })
  expect(result.current).toEqual({
    b: { key: 1, points: 5, ranks: 1 },
    a: { key: 1, points: 0, ranks: -1 },
  })
  act(() => {
    vi.advanceTimersByTime(4000)
  })
  expect(result.current).toEqual({})
})

it('ignores a board with nothing new', () => {
  const { result, rerender } = renderHook(({ teams }) => useScoreChanges(teams), {
    initialProps: { teams: undefined as TeamScore[] | undefined },
  })
  rerender({ teams: [team('a', 1, 1)] })
  rerender({ teams: [team('a', 1, 1)] })
  expect(result.current).toEqual({})
})
