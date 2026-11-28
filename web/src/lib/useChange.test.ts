import { renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import { useChange } from './useChange'

it('counts changes after the first value it sees', () => {
  const { result, rerender } = renderHook(({ v, ready }) => useChange(v, ready), {
    initialProps: { v: undefined as string | undefined, ready: false },
  })
  rerender({ v: 'checking', ready: false })
  expect(result.current.count).toBe(0)
  rerender({ v: 'checking', ready: true })
  expect(result.current.count).toBe(0)
  rerender({ v: 'correct', ready: true })
  expect(result.current).toMatchObject({ count: 1, from: 'checking', to: 'correct' })
  rerender({ v: 'correct', ready: true })
  expect(result.current.count).toBe(1)
})
