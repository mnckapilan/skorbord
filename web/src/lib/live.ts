import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

/** Keeps all queries fresh: refetch on server `changed` events, reconnects and tab focus. */
export function useLiveUpdates(url = '/api/events') {
  const queryClient = useQueryClient()

  useEffect(() => {
    const invalidate = () => void queryClient.invalidateQueries()
    const onVisible = () => {
      if (document.visibilityState === 'visible') invalidate()
    }

    const source = new EventSource(url)
    let opened = false
    source.addEventListener('changed', invalidate)
    source.addEventListener('open', () => {
      // First open is the initial load; later opens are reconnects.
      if (opened) invalidate()
      opened = true
    })
    document.addEventListener('visibilitychange', onVisible)

    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      source.close()
    }
  }, [queryClient, url])
}
