import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from '@/components/ui/toast'

/** A host action: refetch everything on success, toast the server's `detail` on failure. */
export function useAdminAction<V = void>(fn: (v: V) => Promise<unknown>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => queryClient.invalidateQueries(),
    onError: (e) =>
      toast.add({ title: "That didn't work", description: e.message, type: 'error' }),
  })
}
