import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { BackHome } from '@/components/BackHome'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { inviteCode, joinErrorMessage } from '@/lib/invite'
import { joinInfoQuery } from '@/lib/queries'

/** Join with a code: for when the link didn't make it to your phone, only the code did. */
export function JoinCode() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const code = inviteCode(text)
  // Look the code up here, so a typo gets a message on this screen instead of a dead end.
  const find = useMutation({
    mutationFn: (c: string) => queryClient.fetchQuery(joinInfoQuery(c)),
    onSuccess: (_, c) => void navigate(`/join/${encodeURIComponent(c)}`),
  })

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (code) find.mutate(code)
  }

  return (
    <Screen title="Join a game" aside={<BackHome />}>
      <Card className="-rotate-1 bg-brand text-brand-foreground">
        <CardContent className="space-y-1">
          <p className="text-lg font-heading">Your host has a code for each team.</p>
          <p>Type it in, or paste the whole join link. Next you pick your name.</p>
        </CardContent>
      </Card>
      <form id="join-code" onSubmit={submit} className="space-y-2">
        <label htmlFor="code" className="text-lg font-heading">
          Team code
        </label>
        <Input
          id="code"
          value={text}
          autoCapitalize="off"
          autoCorrect="off"
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="go"
          placeholder="e.g. h3Kx9_Pq2mZa"
          aria-invalid={find.isError}
          aria-describedby={find.isError ? 'code-error' : undefined}
          className="h-16 text-center font-mono text-2xl tracking-widest aria-invalid:border-urgent"
          onChange={(e) => {
            setText(e.target.value)
            find.reset()
          }}
        />
      </form>
      {find.error && (
        <p
          id="code-error"
          role="alert"
          className="rounded-base border-3 border-border bg-urgent p-3 font-heading text-white"
        >
          {joinErrorMessage(find.error)}
        </p>
      )}
      <StickyBar>
        <Button
          type="submit"
          form="join-code"
          size="xl"
          className="w-full"
          disabled={!code || find.isPending}
        >
          Find my team
        </Button>
      </StickyBar>
    </Screen>
  )
}
