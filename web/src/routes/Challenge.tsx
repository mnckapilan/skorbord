import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChallengeBadge } from '@/components/ChallengeCard'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { toast } from '@/components/ui/toast'
import { submitAnswer } from '@/lib/api'
import { isOpen, pointsFor } from '@/lib/challenges'
import { gameQuery, mySubmissionsQuery } from '@/lib/queries'
import { getSession } from '@/lib/session'

export function Challenge() {
  const { gameId = '', challengeId = '' } = useParams()
  const queryClient = useQueryClient()
  const session = getSession()
  const mine = session?.gameId === gameId ? session : null
  const game = useQuery(gameQuery(gameId))
  const submissions = useQuery({
    ...mySubmissionsQuery(mine?.token ?? ''),
    enabled: mine !== null,
  })
  const [answer, setAnswer] = useState('')
  const submit = useMutation({
    mutationFn: (text: string) => submitAnswer(mine?.token ?? '', challengeId, text),
    onSuccess: () => toast.add({ title: 'Answer locked in', type: 'success' }),
    // Success or not, the server's view of our team's answers is the truth.
    onSettled: () => queryClient.invalidateQueries(),
  })

  if (game.isPending) return <Screen title="Loading…" />
  if (game.error) return <ErrorScreen title="Challenge" message={game.error.message} />

  const round = game.data.rounds.find((r) =>
    r.challenges.some((c) => c.id === challengeId),
  )
  const challenge = round?.challenges.find((c) => c.id === challengeId)
  if (!round || !challenge) {
    return <ErrorScreen title="Challenge" message="There's no such challenge." />
  }

  const answered = submissions.data?.find((s) => s.challenge_id === challengeId)
  const open = isOpen(game.data, round, challenge)
  const points = pointsFor(round, challenge)
  const canAnswer = mine !== null && open && submissions.isSuccess && !answered

  const onSubmit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (answer.trim() !== '' && !submit.isPending) submit.mutate(answer.trim())
  }

  return (
    <Screen title={round.title}>
      <Link to={`/g/${gameId}`} className="inline-block py-3 underline">
        ← Back to challenges
      </Link>
      <Card>
        <CardContent className="space-y-3">
          <p className="text-xl font-heading">{challenge.prompt}</p>
          <div className="flex items-center gap-3">
            <span>
              {points} {points === 1 ? 'pt' : 'pts'}
              {round.double_points && ' (double points round)'}
            </span>
            <ChallengeBadge challenge={challenge} submission={answered} open={open} />
          </div>
        </CardContent>
      </Card>

      {submissions.error && <p role="alert">{submissions.error.message}</p>}
      {submit.error && <p role="alert">{submit.error.message}</p>}

      {answered ? (
        <Card>
          <CardContent className="space-y-1">
            <p className="text-sm">Your team&apos;s answer</p>
            <p className="text-xl font-heading">{answered.answer}</p>
            <p>
              Answered by {answered.player_name}:{' '}
              {answered.result === 'correct'
                ? `✓ +${answered.points}`
                : answered.result === 'incorrect'
                  ? '✗ not quite'
                  : 'waiting for a result'}
            </p>
          </CardContent>
        </Card>
      ) : challenge.type !== 'quiz' ? (
        <p>Coming soon.</p>
      ) : !open ? (
        <p>This challenge isn&apos;t open.</p>
      ) : mine === null ? (
        <p>Open your team&apos;s join link on this phone to answer.</p>
      ) : (
        canAnswer && (
          <form id="answer-form" onSubmit={onSubmit} className="space-y-2">
            <label htmlFor="answer" className="text-lg font-heading">
              Your answer
            </label>
            <Input
              id="answer"
              value={answer}
              maxLength={200}
              autoComplete="off"
              enterKeyHint="send"
              onChange={(e) => setAnswer(e.target.value)}
            />
            <p className="text-sm">Your team gets one answer.</p>
          </form>
        )
      )}

      {canAnswer && (
        <StickyBar aboveTabs>
          <Button
            type="submit"
            form="answer-form"
            size="xl"
            className="w-full"
            disabled={submit.isPending || answer.trim() === ''}
          >
            Submit answer
          </Button>
        </StickyBar>
      )}
    </Screen>
  )
}
