import { afterEach, expect, it, vi } from 'vitest'
import { ApiError, fetchGame, getJSON } from './api'
import { jsonResponse } from '@/test/utils'

afterEach(() => vi.restoreAllMocks())

it('returns parsed JSON on 2xx', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ status: 'ok' }))
  await expect(getJSON('/api/health')).resolves.toEqual({ status: 'ok' })
})

it('throws ApiError on non-2xx', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response('nope', { status: 500, statusText: 'Server Error' }),
  )
  const err: unknown = await fetchGame().catch((e: unknown) => e)
  expect(err).toBeInstanceOf(ApiError)
  expect((err as ApiError).status).toBe(500)
})
