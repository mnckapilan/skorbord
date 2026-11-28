import { Link } from 'react-router-dom'
import { KindIcon } from '@/components/KindIcon'
import { TeamChips } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import type {
  MySubmission,
  PublicChallenge,
  PublicRound,
  TeamAnswer,
  TeamView,
} from '@/lib/api'
import { isPlayable, pointsFor } from '@/lib/challenges'
import { cn } from '@/lib/utils'

export function ChallengeBadge({
  challenge,
  submission,
  open,
}: {
  challenge: PublicChallenge
  submission: MySubmission | undefined
  open: boolean
}) {
  if (submission) {
    if (submission.result === 'correct') return <Badge>✓ +{submission.points}</Badge>
    if (submission.result === 'incorrect') return <Badge variant="neutral">✗</Badge>
    return <Badge variant="neutral">Pending</Badge>
  }
  if (!isPlayable(challenge)) return <Badge variant="neutral">Soon</Badge>
  return open ? <Badge>Open</Badge> : <Badge variant="neutral">Closed</Badge>
}

/** The card's right-hand slot: what it's worth, or how your team did once answered. */
function PointsBadge({
  points,
  double,
  submission,
  live,
}: {
  points: number
  double: boolean
  submission: MySubmission | undefined
  live: boolean
}) {
  if (submission?.result === 'correct') return <Badge>✓ +{submission.points}</Badge>
  if (submission?.result === 'incorrect') return <Badge variant="neutral">✗ 0</Badge>
  return (
    <Badge
      variant="neutral"
      className={cn('flex-col gap-0 leading-tight', !live && 'opacity-60')}
    >
      <span>
        {points} {points === 1 ? 'pt' : 'pts'}
      </span>
      {double && <span className="text-xs">x2</span>}
    </Badge>
  )
}

/** A tappable challenge: kind, prompt, worth, how your team and the others are doing. */
export function ChallengeCard({
  number,
  gameId,
  round,
  challenge,
  submission,
  live,
  teams,
  answers,
  myTeamId,
}: {
  number: number
  gameId: string
  round: PublicRound
  challenge: PublicChallenge
  submission: MySubmission | undefined
  live: boolean
  teams: TeamView[]
  answers: TeamAnswer[]
  myTeamId: string | null
}) {
  const points = pointsFor(round, challenge)
  return (
    <Link to={`/g/${gameId}/c/${challenge.id}`} className="block">
      <Card
        className={cn(
          'active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
          submission && 'opacity-70',
        )}
      >
        <CardContent className="flex gap-4">
          <div className="flex w-10 shrink-0 flex-col items-center gap-2 border-r-3 border-border pr-4">
            <span
              className="text-3xl leading-none font-heading tabular-nums"
              aria-label={`Challenge ${number}`}
            >
              {number}
            </span>
            <KindIcon kind={challenge.kind} />
          </div>
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <p className="line-clamp-3 text-lg leading-snug font-heading">
                {challenge.prompt}
              </p>
              <PointsBadge
                points={points}
                double={round.double_points}
                submission={submission}
                live={live}
              />
            </div>
            <TeamChips teams={teams} answers={answers} myTeamId={myTeamId} />
          </div>
        </CardContent>
      </Card>
    </Link>
  )
}
