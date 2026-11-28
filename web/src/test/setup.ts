import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

class NoopEventSource {
  addEventListener() {}
  removeEventListener() {}
  close() {}
}
vi.stubGlobal('EventSource', NoopEventSource)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.stubGlobal('EventSource', NoopEventSource)
})
