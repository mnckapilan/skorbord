import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { PublicChallenge } from '@/lib/api'

/** Placeholder for a challenge that can't be answered yet (numbers, for now). */
export function ChallengeStub({ kind }: { kind: PublicChallenge['kind'] }) {
  const label = kind === 'number' ? 'Number' : 'Text'
  return (
    <>
      <div className="space-y-2">
        <label htmlFor="answer" className="text-lg font-heading">
          Your answer
        </label>
        <Input id="answer" disabled inputMode={kind === 'number' ? 'decimal' : 'text'} />
        <p className="text-sm">{label} answers are coming soon.</p>
      </div>
      <StickyBar aboveTabs>
        <Button size="xl" className="w-full" disabled>
          Submit answer
        </Button>
      </StickyBar>
    </>
  )
}
