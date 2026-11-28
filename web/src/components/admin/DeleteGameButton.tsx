import { useMutation } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { toast } from '@/components/ui/toast'
import { deleteGame } from '@/lib/api'
import { forgetAdminToken } from '@/lib/session'

const CONFIRM =
  'Delete this game for good? Teams, players, answers and photos are all removed. ' +
  'This cannot be undone.'

/** Deletes the whole game, then forgets its admin link on this phone. */
export function DeleteGameButton({ gameId, token }: { gameId: string; token: string }) {
  const navigate = useNavigate()
  const remove = useMutation({
    mutationFn: () => deleteGame(gameId, token),
    onSuccess: () => {
      forgetAdminToken(gameId)
      toast.add({ title: 'Game deleted', type: 'success' })
      void navigate('/', { replace: true })
    },
    onError: (e) =>
      toast.add({ title: "That didn't work", description: e.message, type: 'error' }),
  })
  return (
    <Button
      variant="neutral"
      className="w-full"
      disabled={remove.isPending}
      onClick={() => {
        if (window.confirm(CONFIRM)) remove.mutate()
      }}
    >
      Delete game
    </Button>
  )
}
