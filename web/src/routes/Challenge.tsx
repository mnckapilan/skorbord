import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { useParams } from 'react-router-dom'
import { ChallengeBadge } from '@/components/ChallengeCard'
import { ChallengeStub } from '@/components/ChallengeStub'
import { Countdown } from '@/components/Countdown'
import { ErrorScreen } from '@/components/ErrorScreen'
import { KindIcon } from '@/components/KindIcon'
import { OtherTeams } from '@/components/OtherTeams'
import { PhotoAnswer } from '@/components/PhotoAnswer'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { toast } from '@/components/ui/toast'
import { submitAnswer } from '@/lib/api'
import { isOpen, isPlayable, pointsFor, roundStatus, takesPhoto } from '@/lib/challenges'
import { useGameData } from '@/lib/useGameData'

export function Challenge() {
  const { gameId = '', challengeId = '' } = useParams()
  const queryClient = useQueryClient()
  const { mine, game, submissions, answers } = useGameData(gameId)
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
  const photo = takesPhoto(challenge)
  const hunt = challenge.type === 'price_hunt'
  const isItem = challenge.type === 'item'
  // Mirrors the server: text answers are final; a photo the host rejected or the judge couldn't
  // read can be replaced (the old one is kept); in a price hunt a better tag can be sent once
  // the last one is judged.
  const retake = answered?.result === 'retake'
  const retry =
    photo &&
    answered !== undefined &&
    (hunt ? answered.result !== 'checking' : answered.result === 'incorrect' || retake)
  const canAnswer = mine !== null && open && submissions.isSuccess && (!answered || retry)

  const onSubmit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (answer.trim() !== '' && !submit.isPending) submit.mutate(answer.trim())
  }

  return (
    <Screen
      title={`Challenge ${round.challenges.indexOf(challenge) + 1}`}
      back={{ to: `/g/${gameId}/r/${round.id}`, label: round.title }}
      aside={
        roundStatus(game.data, round.id) === 'live' && (
          <Countdown
            key={game.data.clock.deadline}
            clock={game.data.clock}
            gameId={gameId}
            className="text-2xl"
          />
        )
      }
    >
      <Card>
        <CardContent className="space-y-3">
          <p className="flex items-start gap-2 text-xl font-heading">
            <KindIcon kind={challenge.kind} className="mt-1 size-6 shrink-0" />
            {challenge.prompt}
          </p>
          <div className="flex items-center gap-3">
            <span>
              {hunt && 'up to '}
              {points} {points === 1 ? 'pt' : 'pts'}
              {round.double_points && ' (double points round)'}
            </span>
            <ChallengeBadge challenge={challenge} submission={answered} open={open} />
          </div>
        </CardContent>
      </Card>

      {submissions.error && <p role="alert">{submissions.error.message}</p>}
      {submit.error && <p role="alert">{submit.error.message}</p>}

      {answered && (
        <Card>
          <CardContent className="space-y-1">
            <p className="text-sm">
              Your team&apos;s {answered.photo_url ? 'photo' : 'answer'}
            </p>
            {answered.photo_url ? (
              <img
                src={answered.photo_url}
                alt="Your team's answer"
                className="w-full rounded-base border-3 border-border object-contain"
              />
            ) : (
              <p className="text-xl font-heading">{answered.answer}</p>
            )}
            {answered.found && <p className="font-heading">{answered.found}</p>}
            <p>
              Answered by {answered.player_name}:{' '}
              {answered.result === 'correct'
                ? `✓ +${answered.points}`
                : answered.result === 'incorrect'
                  ? retry && !hunt
                    ? "✗ that one didn't count"
                    : '✗ not quite'
                  : answered.result === 'checking'
                    ? `Checking your ${photo ? 'photo' : 'answer'}…`
                    : answered.result === 'review'
                      ? 'The host will check this one.'
                      : retake
                        ? "We couldn't read it. Take it again so it's sharp and fills the frame."
                        : 'waiting for a result'}
            </p>
          </CardContent>
        </Card>
      )}

      {answered && !canAnswer ? null : !isPlayable(challenge) ? (
        <ChallengeStub kind={challenge.kind} />
      ) : !open ? (
        <p>This challenge isn&apos;t open.</p>
      ) : mine === null ? (
        <p>Open your team&apos;s join link on this phone to answer.</p>
      ) : photo ? (
        canAnswer && (
          <>
            {hunt && (
              <p className="text-sm">
                The best tag across all teams scores the most. You can send a better one
                until the round ends; your latest counts.
              </p>
            )}
            {retry && (
              <p className="font-heading">
                {retake
                  ? hunt
                    ? 'Retake the tag: get close, avoid glare, and make sure the price and the article number are readable.'
                    : 'Retake the photo:'
                  : hunt
                    ? 'Found a better one? Send its tag:'
                    : 'Try another photo:'}
              </p>
            )}
            <PhotoAnswer token={mine.token} challengeId={challenge.id} />
          </>
        )
      ) : (
        canAnswer && (
          <form id="answer-form" onSubmit={onSubmit} className="space-y-2">
            <label htmlFor="answer" className="text-lg font-heading">
              {isItem ? 'Item number' : 'Your answer'}
            </label>
            <Input
              id="answer"
              value={answer}
              maxLength={200}
              autoComplete="off"
              enterKeyHint="send"
              inputMode={isItem ? 'decimal' : undefined}
              placeholder={isItem ? '002.638.50' : undefined}
              onChange={(e) => setAnswer(e.target.value)}
            />
            <p className="text-sm">
              {isItem && "It's on the price tag. "}Your team gets one answer.
            </p>
          </form>
        )
      )}

      <OtherTeams
        teams={game.data.teams}
        answers={answers.get(challenge.id) ?? []}
        myTeamId={mine?.teamId ?? null}
      />

      {canAnswer && !photo && (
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
