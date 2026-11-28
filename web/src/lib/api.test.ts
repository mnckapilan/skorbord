import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getJSON, postJSON, del, uploadPhoto } from './api'
import { FakeXHR, jsonResponse, mockApi, stubXHR } from '@/test/utils'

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

describe('uploadPhoto', () => {
  beforeEach(() => stubXHR())

  it('posts multipart with the token and reports progress', async () => {
    const progress = vi.fn()
    const done = uploadPhoto('ptok', 'c5', [new Blob(['jpeg'])], progress)
    const xhr = FakeXHR.last!
    expect([xhr.method, xhr.url]).toEqual(['POST', '/api/submissions/photo'])
    expect(xhr.headers).toEqual({
      Accept: 'application/json',
      Authorization: 'Bearer ptok',
    })
    xhr.progress(1, 4)
    xhr.upload.onprogress?.({ lengthComputable: false } as ProgressEvent)
    expect(progress).toHaveBeenCalledExactlyOnceWith(0.25)
    xhr.respond(201, { id: 's1' })
    await expect(done).resolves.toEqual({ id: 's1' })
  })

  it('works without a progress callback', async () => {
    const done = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.progress(1, 2)
    FakeXHR.last!.respond(201, { id: 's1' })
    await expect(done).resolves.toEqual({ id: 's1' })
  })

  it('carries the server detail', async () => {
    const done = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.respond(413, { detail: 'That photo is too big.' }, 'Too Large')
    const err: unknown = await done.catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(413)
    expect((err as ApiError).message).toBe('That photo is too big.')
  })

  it('falls back to the status line for a non-JSON error', async () => {
    const done = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.respond(502, '<html>Bad gateway</html>', 'Bad Gateway')
    await expect(done).rejects.toThrow('502 Bad Gateway (/api/submissions/photo)')
  })

  it('explains a network failure or timeout', async () => {
    const failed = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.fail()
    await expect(failed).rejects.toThrow('The upload failed.')
    const timedOut = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.ontimeout?.()
    await expect(timedOut).rejects.toThrow('The upload failed.')
  })
})
