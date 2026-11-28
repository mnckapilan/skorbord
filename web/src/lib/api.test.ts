import { afterEach, expect, it, vi } from 'vitest'
import { ApiError, getJSON, postJSON, del } from './api'
import { jsonResponse, mockApi } from '@/test/utils'

afterEach(() => vi.restoreAllMocks())

it('returns parsed JSON on 2xx', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ status: 'ok' }))
  await expect(getJSON('/api/health')).resolves.toEqual({ status: 'ok' })
})

it('throws ApiError with the status line when there is no detail', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response('nope', { status: 500, statusText: 'Server Error' }),
  )
  const err: unknown = await getJSON('/x').catch((e: unknown) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect((err as ApiError).status).toBe(500)
  expect((err as ApiError).message).toContain('500')
})

it('carries the server detail', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    jsonResponse({ detail: 'Name taken.' }, { status: 409 }),
  )
  const err: unknown = await postJSON('/x', { a: 1 }).catch((e: unknown) => e)
  expect((err as ApiError).detail).toBe('Name taken.')
  expect((err as ApiError).message).toBe('Name taken.')
})

it('sends JSON bodies and headers, and handles 204', async () => {
  const calls = mockApi({ 'DELETE /x': () => new Response(null, { status: 204 }) })
  await expect(del('/x', { 'X-Admin-Token': 't' })).resolves.toBeUndefined()
  expect(calls[0]!.headers.get('X-Admin-Token')).toBe('t')
})
