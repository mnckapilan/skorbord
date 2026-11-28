import { EyeOff, Loader2 } from 'lucide-react'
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
import { answerStatus, isPlayable, pointsFor } from '@/lib/challenges'
import { cn } from '@/lib/utils'

const TONE = {
  good: 'bg-green-300',
  bad: 'bg-red-200',
  warn: 'bg-orange-300',
  neutral: 'bg-secondary-background',
} as const

/** Your team's answer in a word or two: Saved, Checking…, ✓ Correct, ✓ Valid, ✗ Wrong… */
export function StatusBadge({
  challenge,
  submission,
}: {
  challenge: PublicChallenge
  submission: MySubmission
}) {
  const status = answerStatus(challenge, submission)
  return (
    <Badge className={TONE[status.tone]} aria-live="polite">
      {status.busy && <Loader2 aria-hidden="true" className="motion-safe:animate-spin" />}
      {submission.result === 'hidden' && <EyeOff aria-hidden="true" />}
      {status.label}
    </Badge>
  )
}

export function ChallengeBadge({
  challenge,
  submission,
  open,
}: {
  challenge: PublicChallenge
  submission: MySubmission | undefined
  open: boolean
}) {
  if (submission) return <StatusBadge challenge={challenge} submission={submission} />
  if (!isPlayable(challenge)) return <Badge variant="neutral">Soon</Badge>
  return open ? <Badge>Open</Badge> : <Badge variant="neutral">Closed</Badge>
}

/** The card's right-hand slot: what it's worth, or how your team did once answered. */
function PointsBadge({
  challenge,
  points,
  double,
  submission,
  live,
}: {
  challenge: PublicChallenge
  points: number
  double: boolean
  submission: MySubmission | undefined
  live: boolean
}) {
  if (submission) return <StatusBadge challenge={challenge} submission={submission} />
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
          <p className="line-clamp-3 min-w-0 flex-1 text-lg leading-snug font-heading">
            {challenge.prompt}
          </p>
          <div className="flex shrink-0 flex-col items-end gap-2">
            <PointsBadge
              challenge={challenge}
              points={points}
              double={round.double_points}
              submission={submission}
              live={live}
            />
            <TeamChips teams={teams} answers={answers} myTeamId={myTeamId} />
          </div>
        </CardContent>
      </Card>
    </Link>
  )
}
