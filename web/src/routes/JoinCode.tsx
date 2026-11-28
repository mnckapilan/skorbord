import { useState, type SubmitEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { BackHome } from '@/components/BackHome'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { inviteCode } from '@/lib/invite'

/** Join with a code: for when the link didn't make it to your phone, only the code did. */
export function JoinCode() {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const code = inviteCode(text)

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (code) void navigate(`/join/${encodeURIComponent(code)}`)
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
          className="h-16 text-center font-mono text-2xl tracking-widest"
          onChange={(e) => setText(e.target.value)}
        />
      </form>
      <StickyBar>
        <Button
          type="submit"
          form="join-code"
          size="xl"
          className="w-full"
          disabled={!code}
        >
          Find my team
        </Button>
      </StickyBar>
    </Screen>
  )
}
