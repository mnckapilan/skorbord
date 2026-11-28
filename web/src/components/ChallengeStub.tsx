import { Camera } from 'lucide-react'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { PublicChallenge } from '@/lib/api'

/** Placeholder for a challenge that can't be answered yet: photo, number or text. */
export function ChallengeStub({ kind }: { kind: PublicChallenge['kind'] }) {
  if (kind === 'photo') {
    return (
      <>
        <div className="flex aspect-4/3 flex-col items-center justify-center gap-3 rounded-base border-3 border-dashed border-border p-4 text-center">
          <Camera aria-hidden="true" className="size-16" />
          <p className="font-heading">Photo uploads are coming soon</p>
        </div>
        <StickyBar aboveTabs>
          <Button size="xl" className="w-full" disabled>
            <Camera aria-hidden="true" /> Take photo
          </Button>
        </StickyBar>
      </>
    )
  }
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
