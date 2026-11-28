import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { copyLink, joinUrl } from '@/lib/share'

/** The one code players need: show it on your phone or read it out. */
export function JoinCodeSection({ code }: { code: string }) {
  return (
    <section aria-labelledby="join-code-heading">
      <Card className="bg-brand text-brand-foreground">
        <CardContent className="space-y-3 text-center">
          <h2 id="join-code-heading" className="text-sm tracking-widest uppercase">
            Game code
          </h2>
          <p className="font-mono text-5xl font-heading tracking-[0.3em]">{code}</p>
          <p>Players open Skorbord, tap Join a game and type it in.</p>
          <Button
            variant="neutral"
            className="w-full"
            onClick={() => void copyLink(joinUrl(code), 'Join link')}
          >
            Copy join link
          </Button>
        </CardContent>
      </Card>
    </section>
  )
}
