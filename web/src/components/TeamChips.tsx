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

const MARK = { correct: '✓', incorrect: '✗', pending: '…' }

/** One small chip per other team that answered: colour dot, name and how it went. */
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
    .filter((a) => a.team_id !== myTeamId)
    .flatMap((a) => {
      const team = teams.find((t) => t.id === a.team_id)
      return team ? [{ team, result: a.result }] : []
    })
  if (chips.length === 0) return null
  return (
    <ul className="flex flex-wrap gap-1.5">
      {chips.map(({ team, result }) => (
        <li
          key={team.id}
          aria-label={`${team.name}: ${result}`}
          className="flex items-center gap-1 rounded-base border-2 border-border bg-secondary-background px-1.5 text-xs"
        >
          <TeamDot color={team.color} />
          {team.name} {MARK[result]}
        </li>
      ))}
    </ul>
  )
}
