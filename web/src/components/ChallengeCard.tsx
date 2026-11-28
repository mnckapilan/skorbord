import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import type { MySubmission, PublicChallenge, PublicRound } from '@/lib/api'
import { pointsFor } from '@/lib/challenges'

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
  if (challenge.type !== 'quiz') return <Badge variant="neutral">Coming soon</Badge>
  return open ? <Badge>Open</Badge> : <Badge variant="neutral">Closed</Badge>
}

/** A tappable challenge: prompt, worth and how your team is doing on it. */
export function ChallengeCard({
  gameId,
  round,
  challenge,
  submission,
  open,
}: {
  gameId: string
  round: PublicRound
  challenge: PublicChallenge
  submission: MySubmission | undefined
  open: boolean
}) {
  const points = pointsFor(round, challenge)
  return (
    <Link to={`/g/${gameId}/c/${challenge.id}`} className="block">
      <Card className="active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none">
        <CardContent className="flex min-h-14 items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="line-clamp-2 font-heading">{challenge.prompt}</p>
            <p className="text-sm">
              {points} {points === 1 ? 'pt' : 'pts'}
              {round.double_points && ' · x2'}
            </p>
          </div>
          <ChallengeBadge challenge={challenge} submission={submission} open={open} />
        </CardContent>
      </Card>
    </Link>
  )
}
