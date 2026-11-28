import { Link } from 'react-router-dom'
import { cn } from '@/lib/utils'
import type { PublicRound } from '@/lib/api'
import type { teamProgress } from '@/lib/challenges'

type Progress = ReturnType<typeof teamProgress>

// Compact one-line row (a full Card is too tall for a single line of text).
const row = 'flex min-h-14 items-center rounded-base border-3 border-border px-4'

/** A round that is over (tappable, review) or still to come (muted, not tappable). */
export function RoundRow({
  gameId,
  round,
  done,
  upNext,
  progress,
}: {
  gameId: string
  round: PublicRound
  done: boolean
  upNext: boolean
  progress: Progress | null
}) {
  if (!done) {
    return (
      <div
        className={cn(row, 'justify-between gap-3 bg-secondary-background opacity-60')}
      >
        <span className="font-heading">
          {round.title} · {round.minutes} min
        </span>
        <span className="flex gap-2 text-sm">
          {round.double_points && <span>x2</span>}
          {upNext && <span>Up next</span>}
        </span>
      </div>
    )
  }
  return (
    <Link
      to={`/g/${gameId}/r/${round.id}`}
      className={cn(
        row,
        'bg-secondary-background shadow-shadow active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
      )}
    >
      <span className="font-heading">
        {round.title} · Done
        {progress && ` · ${progress.done}/${progress.total} · +${progress.points} pts`}
      </span>
    </Link>
  )
}
