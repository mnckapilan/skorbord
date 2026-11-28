import type { TeamAnswer, TeamView } from '@/lib/api'

export function TeamDot({ color }: { color: string }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-3 shrink-0 rounded-full border-2 border-border"
      style={{ backgroundColor: color }}
    />
  )
}

/** One small chip per other team that has done it (answered correctly): colour dot and name. */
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
    .flatMap((a) => teams.filter((t) => t.id === a.team_id))
  if (chips.length === 0) return null
  return (
    <ul className="flex flex-col items-end gap-1.5">
      {chips.map((team) => (
        <li
          key={team.id}
          aria-label={`${team.name} did it`}
          className="flex items-center gap-1 rounded-base border-2 border-border bg-secondary-background px-1.5 text-xs"
        >
          <TeamDot color={team.color} />
          {team.name}
        </li>
      ))}
    </ul>
  )
}
