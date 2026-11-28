import { TeamDot } from '@/components/TeamChips'
import { Card, CardContent } from '@/components/ui/card'
import type { TeamAnswer, TeamView } from '@/lib/api'

const STATUS = {
  correct: '✓ correct',
  incorrect: '✗ wrong',
  pending: 'Answered',
  checking: 'Answered',
  review: 'Answered',
  retake: 'Answered',
  hidden: 'Answered',
}

/** How every other team did on one challenge. */
export function OtherTeams({
  teams,
  answers,
  myTeamId,
}: {
  teams: TeamView[]
  answers: TeamAnswer[]
  myTeamId: string | null
}) {
  const others = teams.filter((t) => t.id !== myTeamId)
  if (others.length === 0) return null
  return (
    <section aria-labelledby="other-teams" className="space-y-2">
      <h2 id="other-teams" className="text-xl">
        Other teams
      </h2>
      <Card>
        <CardContent>
          <ul className="space-y-2">
            {others.map((team) => {
              const answer = answers.find((a) => a.team_id === team.id)
              return (
                <li key={team.id} className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-2">
                    <TeamDot color={team.color} />
                    {team.name}
                  </span>
                  <span>
                    {answer?.first
                      ? '✓ first'
                      : answer
                        ? STATUS[answer.result]
                        : 'Not yet'}
                  </span>
                </li>
              )
            })}
          </ul>
        </CardContent>
      </Card>
    </section>
  )
}
