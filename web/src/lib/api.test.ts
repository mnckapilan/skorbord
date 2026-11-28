import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ApiError,
  NET,
  NetworkError,
  del,
  getJSON,
  postJSON,
  sendError,
  uploadPhoto,
} from './api'
import { FakeXHR, jsonResponse, mockApi, stubXHR } from '@/test/utils'

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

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

  it('fails with a NetworkError when the connection drops', async () => {
    const failed = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.fail()
    const err: unknown = await failed.catch((e: unknown) => e)
    expect(err).toBeInstanceOf(NetworkError)
    expect((err as NetworkError).reason).toBe('offline')
  })

  it('gives up on an upload that stalls, but not on a slow one', async () => {
    vi.useFakeTimers()
    const done = uploadPhoto('t', 'c', [new Blob(['x'])])
    const xhr = FakeXHR.last!
    for (let i = 1; i <= 4; i++) {
      vi.advanceTimersByTime(NET.uploadStallMs - 1)
      xhr.progress(i, 4) // still moving: keeps going
    }
    xhr.sent()
    vi.advanceTimersByTime(NET.uploadStallMs - 1)
    expect(xhr.aborted).toBe(false)
    vi.advanceTimersByTime(1) // no response either
    expect(xhr.aborted).toBe(true)
    const err: unknown = await done.catch((e: unknown) => e)
    expect((err as NetworkError).reason).toBe('timeout')
  })

  it('stops the stall timer once the server answers', async () => {
    vi.useFakeTimers()
    const done = uploadPhoto('t', 'c', [new Blob(['x'])])
    FakeXHR.last!.respond(201, { id: 's1' })
    await expect(done).resolves.toEqual({ id: 's1' })
    vi.advanceTimersByTime(NET.uploadStallMs)
    expect(FakeXHR.last!.aborted).toBe(false)
  })
})

describe('network failures', () => {
  it('turns a failed fetch into a NetworkError', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    const err: unknown = await getJSON('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(NetworkError)
    expect((err as NetworkError).message).toBe(
      'No connection. Check your Wi-Fi or mobile data and try again.',
    )
  })

  it('gives up on a request with no response', async () => {
    vi.useFakeTimers()
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () =>
            reject(new DOMException('', 'AbortError')),
          )
        }),
    )
    const done = getJSON('/x').catch((e: unknown) => e)
    await vi.advanceTimersByTimeAsync(NET.requestTimeoutMs)
    const err = await done
    expect((err as NetworkError).reason).toBe('timeout')
    expect((err as NetworkError).message).toContain('too slow')
  })

  it('leaves other errors alone', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('not json'))
    await expect(getJSON('/x')).rejects.toBeInstanceOf(SyntaxError)
  })
})

describe('sendError', () => {
  it('passes server errors through', () => {
    expect(sendError(new ApiError(409, '', '/x', 'Locked.'), 'answer')).toBe('Locked.')
  })

  it("says a network failure means we can't tell, not that it didn't send", () => {
    expect(sendError(new NetworkError('offline'), 'answer')).toBe(
      "No connection, so we can't tell whether your answer got through. Not showing up? Send again.",
    )
    expect(sendError(new NetworkError('timeout'), 'photos')).toMatch(
      /^The connection is too slow, so we can't tell whether your photos got through/,
    )
  })
})
