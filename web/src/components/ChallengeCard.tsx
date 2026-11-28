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

/** A tappable challenge: kind, prompt, worth, how your team and the others are doing. */
export function ChallengeCard({
  gameId,
  round,
  challenge,
  submission,
  open,
  teams,
  answers,
  myTeamId,
}: {
  gameId: string
  round: PublicRound
  challenge: PublicChallenge
  submission: MySubmission | undefined
  open: boolean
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
        <CardContent className="min-h-14 space-y-2">
          <div className="flex items-center justify-between gap-3">
            <KindIcon kind={challenge.kind} />
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 font-heading">{challenge.prompt}</p>
              <p className="text-sm">
                {points} {points === 1 ? 'pt' : 'pts'}
                {round.double_points && ' · x2'}
              </p>
            </div>
            <ChallengeBadge challenge={challenge} submission={submission} open={open} />
          </div>
          <TeamChips teams={teams} answers={answers} myTeamId={myTeamId} />
        </CardContent>
      </Card>
    </Link>
  )
}
