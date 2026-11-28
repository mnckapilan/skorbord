import { Eye, EyeOff, Lock, LockKeyhole, Pencil } from 'lucide-react'
import type { PublicChallenge } from '@/lib/api'
import { LOCK_LABEL, REVEAL_LABEL } from '@/lib/challenges'

const LOCK_ICON = { never: Pencil, when_correct: LockKeyhole, on_submit: Lock }

const rule = 'inline-flex items-center gap-1.5'

/** One quiet line: whether the answer can be changed, and when the result shows. */
export function AnswerRules({ challenge }: { challenge: PublicChallenge }) {
  const LockIcon = LOCK_ICON[challenge.locks]
  const RevealIcon = challenge.reveal === 'end' ? EyeOff : Eye
  return (
    <ul
      className="flex flex-col gap-1 text-sm text-foreground/70"
      aria-label="Answer rules"
    >
      <li className={rule}>
        <LockIcon aria-hidden="true" className="size-4" />
        {LOCK_LABEL[challenge.locks]}
      </li>
      <li className={rule}>
        <RevealIcon aria-hidden="true" className="size-4" />
        {REVEAL_LABEL[challenge.reveal]}
      </li>
    </ul>
  )
}
