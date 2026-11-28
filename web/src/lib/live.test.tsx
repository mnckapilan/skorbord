import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, expect, it, vi } from 'vitest'
import { useLiveUpdates } from './live'

class MockEventSource {
  static instances: MockEventSource[] = []
  listeners: Record<string, (() => void)[]> = {}
  closed = false
  constructor(public url: string) {
    MockEventSource.instances.push(this)
  }
  addEventListener(type: string, fn: () => void) {
    ;(this.listeners[type] ??= []).push(fn)
  }
  emit(type: string) {
    this.listeners[type]?.forEach((fn) => fn())
  }
  close() {
    this.closed = true
  }
}

function setup() {
  const queryClient = new QueryClient()
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const hook = renderHook(() => useLiveUpdates(), { wrapper })
  const source = MockEventSource.instances[0]!
  return { invalidate, source, ...hook }
}

beforeEach(() => {
  MockEventSource.instances = []
  vi.stubGlobal('EventSource', MockEventSource)
})

it('opens a single EventSource and invalidates on `changed`', () => {
  const { invalidate, source } = setup()
  expect(MockEventSource.instances).toHaveLength(1)
  expect(source.url).toBe('/api/events')
  source.emit('changed')
  expect(invalidate).toHaveBeenCalledTimes(1)
})

it('invalidates on reconnect but not on the first open', () => {
  const { invalidate, source } = setup()
  source.emit('open')
  expect(invalidate).not.toHaveBeenCalled()
  source.emit('open')
  expect(invalidate).toHaveBeenCalledTimes(1)
})

it('invalidates when the tab becomes visible', () => {
  const { invalidate } = setup()
  document.dispatchEvent(new Event('visibilitychange'))
  expect(invalidate).toHaveBeenCalledTimes(1)
})

it('cleans up on unmount', () => {
  const { invalidate, source, unmount } = setup()
  unmount()
  expect(source.closed).toBe(true)
  document.dispatchEvent(new Event('visibilitychange'))
  expect(invalidate).not.toHaveBeenCalled()
})
