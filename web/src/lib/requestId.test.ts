import { renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'
import { newRequestId, sameItems, useRequestIds } from './requestId'

it('makes ids the server accepts, never the same twice', () => {
  const id = newRequestId()
  expect(id).toMatch(/^[0-9a-f]{32}$/)
  expect(newRequestId()).not.toBe(id)
})

it('reuses the id for a resend of the same value, not for a new value or after done', () => {
  const { result } = renderHook(() => useRequestIds<string>())
  const ids = result.current
  const first = ids.for('Croydon')
  expect(ids.for('Croydon')).toBe(first)
  const other = ids.for('Wembley')
  expect(other).not.toBe(first)
  ids.done()
  expect(ids.for('Wembley')).not.toBe(other)
})

it('compares lists item by item', () => {
  const a = new Blob(['a'])
  const b = new Blob(['b'])
  const { result } = renderHook(() => useRequestIds<Blob[]>(sameItems))
  const id = result.current.for([a, b])
  expect(result.current.for([a, b])).toBe(id)
  expect(result.current.for([a])).not.toBe(id)
  expect(sameItems([a], [b])).toBe(false)
})
