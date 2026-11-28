import { useMutation } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { BackHome } from '@/components/BackHome'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { createGame } from '@/lib/api'
import { setAdminToken } from '@/lib/session'

export function NewGame() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const create = useMutation({
    mutationFn: () => createGame(title.trim()),
    onSuccess: ({ game_id, admin_token }) => {
      setAdminToken(game_id, admin_token)
      void navigate(`/g/${game_id}/admin`)
    },
  })

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    create.mutate()
  }

  return (
    <Screen title="New game" aside={<BackHome />}>
      <Card className="rotate-1 bg-brand text-brand-foreground">
        <CardContent className="space-y-1">
          <p className="text-lg font-heading">You're the host.</p>
          <p>Name the game, then share each team's invite link and run the clock.</p>
        </CardContent>
      </Card>
      <form id="new-game" onSubmit={submit} className="space-y-2">
        <label htmlFor="title" className="text-lg font-heading">
          Game title
        </label>
        <Input
          id="title"
          value={title}
          maxLength={60}
          placeholder="e.g. Friday at IKEA Wembley"
          required
          onChange={(e) => setTitle(e.target.value)}
        />
      </form>
      {create.error && <p role="alert">{create.error.message}</p>}
      <StickyBar>
        <Button
          type="submit"
          form="new-game"
          size="xl"
          className="w-full"
          disabled={create.isPending || title.trim() === ''}
        >
          Create game
        </Button>
      </StickyBar>
    </Screen>
  )
}
