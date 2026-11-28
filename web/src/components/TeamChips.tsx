import type { TeamAnswer, TeamView } from '@/lib/api'
import { cn } from '@/lib/utils'

export function TeamDot({ color }: { color: string }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-3 shrink-0 rounded-full border-2 border-border"
      style={{ backgroundColor: color }}
    />
  )
}

/**
 * One small chip per other team that has done it (answered correctly): colour dot and name, and
 * "First!" for the team that got a race first.
 */
export function TeamChips({
  teams,
  answers,
  myTeamId,
}: {
  teams: TeamView[]
  answers: TeamAnswer[]
  myTeamId: string | null
}) {
  const chips = answers
    .filter((a) => a.team_id !== myTeamId && a.result === 'correct')
    .flatMap((a) =>
      teams.filter((t) => t.id === a.team_id).map((team) => ({ team, first: a.first })),
    )
  if (chips.length === 0) return null
  return (
    <ul className="flex flex-col items-end gap-1.5">
      {chips.map(({ team, first }) => (
        <li
          key={team.id}
          aria-label={first ? `${team.name} did it first` : `${team.name} did it`}
          className={cn(
            'flex items-center gap-1 rounded-base border-2 border-border px-1.5 text-xs',
            first ? 'bg-main text-main-foreground' : 'bg-secondary-background',
          )}
        >
          <TeamDot color={team.color} />
          {team.name}
          {first && <span className="font-heading uppercase">First!</span>}
        </li>
      ))}
    </ul>
  )
}
