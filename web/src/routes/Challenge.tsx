import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Lock, Pencil } from 'lucide-react'
import { m } from 'motion/react'
import { useEffect, useState, type SubmitEvent } from 'react'
import { useParams } from 'react-router-dom'
import { AnswerRules } from '@/components/AnswerRules'
import { StatusBadge } from '@/components/ChallengeCard'
import { ChallengeStub } from '@/components/ChallengeStub'
import { ErrorScreen } from '@/components/ErrorScreen'
import { HintBox } from '@/components/HintBox'
import { KindIcon } from '@/components/KindIcon'
import { Confetti } from '@/components/motion/Confetti'
import { FirstBadge } from '@/components/FirstBadge'
import { VerdictStamp } from '@/components/motion/VerdictStamp'
import { OtherTeams } from '@/components/OtherTeams'
import { PhotoAnswer } from '@/components/PhotoAnswer'
import { PriceTag } from '@/components/PriceTag'
import { ChallengeAnswers } from '@/components/recap/ChallengeAnswers'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { toast } from '@/components/ui/toast'
import { SendStatus } from '@/components/SendStatus'
import { submitAnswer, type MySubmission } from '@/lib/api'
import {
  isCompared,
  isFirst,
  isOpen,
  isPlayable,
  photoLabels,
  pointsFor,
  racePlaces,
  roundStatus,
  takesPhoto,
  takesTag,
} from '@/lib/challenges'
import { buzz, SHAKE } from '@/lib/motion'
import { useRequestIds } from '@/lib/requestId'
import { useChange } from '@/lib/useChange'
import { useGameData } from '@/lib/useGameData'

export function Challenge() {
  const { gameId = '', challengeId = '' } = useParams()
  const queryClient = useQueryClient()
  const { mine, game, submissions, answers } = useGameData(gameId)
  const [answer, setAnswer] = useState('')
  const [editing, setEditing] = useState(false)
  // Sending the same answer again after a failure is a resend: it can't be stored twice.
  const ids = useRequestIds<string>()
  const submit = useMutation({
    mutationFn: (v: { text: string; requestId: string }) =>
      submitAnswer(mine?.token ?? '', challengeId, v.text, v.requestId),
    onSuccess: () => {
      ids.done()
      setEditing(false)
      toast.add({ title: 'Answer saved', type: 'success' })
    },
    // Success or not, the server's view of our team's answers is the truth.
    onSettled: () => queryClient.invalidateQueries(),
  })

  // Verdicts and new photos that land while you watch get their moment (not ones already in).
  const current = submissions.data?.find((s) => s.challenge_id === challengeId)
  const verdict = useChange(current?.result, submissions.isSuccess)
  const sent = useChange(current?.id, submissions.isSuccess)
  const won = verdict.count > 0 && verdict.to === 'correct' && (current?.points ?? 0) > 0
  const missed =
    verdict.count > 0 && (verdict.to === 'incorrect' || verdict.to === 'retake')
  useEffect(() => {
    if (won) buzz([40, 40, 90])
    else if (missed) buzz(120)
  }, [won, missed, verdict.count])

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
  const tag = takesTag(challenge)
  const isItem = challenge.type === 'item' && !photo
  const guess = challenge.type === 'guess'
  const race = racePlaces(challenge)
  const first = isFirst(answers.get(challenge.id), mine?.teamId ?? null)
  const oneTry = challenge.locks === 'on_submit'
  const labels = photoLabels(challenge)
  const answerPhotos = answered?.photo_urls.length
    ? answered.photo_urls
    : answered?.photo_url
      ? [answered.photo_url]
      : []
  const ready = mine !== null && open && submissions.isSuccess
  // The server says whether the answer may be replaced; a rejected or unreadable one opens the
  // form straight away, anything else behind "Change answer".
  const failed = answered?.result === 'incorrect' || answered?.result === 'retake'
  const showForm = ready && (!answered || (answered.can_change && (editing || failed)))
  const offerChange = ready && answered?.can_change === true && !showForm

  const otherTeams = (
    <OtherTeams
      teams={game.data.teams}
      answers={answers.get(challenge.id) ?? []}
      myTeamId={mine?.teamId ?? null}
    />
  )

  const onSubmit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    const text = answer.trim()
    if (text !== '' && !submit.isPending)
      submit.mutate({ text, requestId: ids.for(text) })
  }
  const startEditing = () => {
    setAnswer(photo ? '' : (answered?.answer ?? ''))
    setEditing(true)
  }

  return (
    <Screen title={`Challenge ${round.challenges.indexOf(challenge) + 1}`}>
      <Card>
        <CardContent className="space-y-4">
          <p className="flex items-start gap-3 text-xl font-heading">
            <KindIcon kind={challenge.kind} className="mt-1 size-6 shrink-0" />
            {challenge.prompt}
          </p>
          {race && (
            <p className="pl-9 text-sm text-foreground/70">
              {race}
              {round.double_points && ' (x2)'}
            </p>
          )}
          <div className="flex items-end justify-between gap-3 border-t-2 border-border/15 pt-4">
            {open ? <AnswerRules challenge={challenge} /> : <span />}
            <PriceTag className="shrink-0">
              {isCompared(challenge) && 'up to '}
              {points} {points === 1 ? 'pt' : 'pts'}
              {round.double_points && ' (x2)'}
            </PriceTag>
          </div>
        </CardContent>
      </Card>

      {mine !== null && challenge.hint_cost != null && (
        <HintBox
          token={mine.token}
          challengeId={challenge.id}
          cost={challenge.hint_cost}
          open={open}
        />
      )}

      {submissions.error && <p role="alert">{submissions.error.message}</p>}
      <SendStatus
        send={submit}
        what={guess ? 'guess' : 'answer'}
        round={{ gameId, clock: game.data.clock }}
      />

      {won && <Confetti key={verdict.count} />}
      {answered && (
        <m.div
          key={missed ? `shake-${verdict.count}` : 'card'}
          className="relative"
          animate={missed ? SHAKE : undefined}
          transition={{ duration: 0.5 }}
        >
          {won && (
            <VerdictStamp
              key={verdict.count}
              label={
                first ? 'First!' : challenge.type === 'price_hunt' ? 'Valid!' : 'Correct!'
              }
            />
          )}
          <Card>
            <CardContent className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm font-heading">
                  Your{' '}
                  {answerPhotos.length > 1
                    ? 'photos'
                    : answerPhotos.length
                      ? 'photo'
                      : guess
                        ? 'guess'
                        : 'answer'}
                </p>
                <span className="flex items-center gap-2">
                  {first && <FirstBadge />}
                  <StatusBadge challenge={challenge} submission={answered} />
                </span>
              </div>
              {answerPhotos.length > 0 ? (
                answerPhotos.map((url, i) => (
                  // A Polaroid: white frame, a slight tilt, dropped onto the card when just sent.
                  <m.div
                    key={url}
                    className="rounded-base border-3 border-border bg-white p-2 pb-6 shadow-shadow"
                    style={{ rotate: i % 2 === 0 ? -1.5 : 1.5 }}
                    initial={sent.count > 0 ? { y: -80, rotate: -12, opacity: 0 } : false}
                    animate={{ y: 0, rotate: i % 2 === 0 ? -1.5 : 1.5, opacity: 1 }}
                    transition={{
                      type: 'spring',
                      stiffness: 260,
                      damping: 18,
                      delay: i * 0.12,
                    }}
                  >
                    <img
                      src={url}
                      alt={
                        answerPhotos.length > 1
                          ? `Your team's photo ${i + 1}${labels[i] ? `: ${labels[i]}` : ''}`
                          : "Your team's answer"
                      }
                      className="w-full border-2 border-border object-contain"
                    />
                  </m.div>
                ))
              ) : (
                <p className="text-xl font-heading">{answered.answer}</p>
              )}
              {answered.found && <p className="font-heading">{answered.found}</p>}
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                <span>By {answered.player_name}</span>
                {answered.attempts > 1 && <span>Changed {answered.attempts - 1}×</span>}
                <LockState submission={answered} open={open} />
              </p>
              {answered.result === 'retake' && (
                <p className="text-sm font-heading">
                  {tag ? 'Get closer. No glare.' : 'Take a sharper photo.'}
                </p>
              )}
            </CardContent>
          </Card>
        </m.div>
      )}

      {answered && !showForm ? null : !isPlayable(challenge) ? (
        <ChallengeStub kind={challenge.kind} />
      ) : !open ? (
        <p>
          {roundStatus(game.data, round.id) === 'done'
            ? 'This round is over.'
            : "This challenge isn't open."}
        </p>
      ) : mine === null ? (
        <p>Open your team&apos;s join link on this phone to answer.</p>
      ) : photo ? (
        showForm && (
          <>
            {answered && (
              <p className="text-lg font-heading">
                New {labels.length > 1 ? 'photos' : 'photo'}
              </p>
            )}
            <PhotoAnswer
              key={answered?.id ?? 'first'}
              token={mine.token}
              challengeId={challenge.id}
              labels={labels}
              sendLabel={oneTry ? 'one try' : undefined}
              onSent={() => setEditing(false)}
              round={{ gameId, clock: game.data.clock }}
            />
            {editing && (
              <Button
                variant="neutral"
                className="w-full"
                onClick={() => setEditing(false)}
              >
                Keep current {labels.length > 1 ? 'photos' : 'photo'}
              </Button>
            )}
          </>
        )
      ) : (
        showForm && (
          <form id="answer-form" onSubmit={onSubmit} className="space-y-2">
            <label htmlFor="answer" className="text-lg font-heading">
              {answered ? 'New ' : 'Your '}
              {isItem ? 'item number' : guess ? 'guess' : 'answer'}
            </label>
            <Input
              id="answer"
              value={answer}
              maxLength={200}
              autoComplete="off"
              enterKeyHint="send"
              inputMode={isItem || guess ? 'decimal' : undefined}
              placeholder={isItem ? '002.638.50' : guess ? 'A number' : undefined}
              onChange={(e) => setAnswer(e.target.value)}
            />
            {isItem && <p className="text-sm">On the price tag</p>}
            {guess && challenge.places && (
              <p className="text-sm">
                Closest: {challenge.places[0]} pts
                {challenge.places.length > 1 && ` · next: ${challenge.places[1]}`}
              </p>
            )}
            {editing && (
              <Button
                type="button"
                variant="neutral"
                className="w-full"
                onClick={() => setEditing(false)}
              >
                Keep current answer
              </Button>
            )}
          </form>
        )
      )}

      {roundStatus(game.data, round.id) === 'done' ? (
        <ChallengeAnswers
          game={game.data}
          challengeId={challenge.id}
          myTeamId={mine?.teamId ?? null}
          fallback={otherTeams}
        />
      ) : (
        otherTeams
      )}

      {showForm && !photo && (
        <StickyBar>
          <Button
            type="submit"
            form="answer-form"
            size="xl"
            className="w-full"
            disabled={submit.isPending || answer.trim() === ''}
          >
            {oneTry ? <Lock aria-hidden="true" /> : null}
            {submit.isPaused
              ? 'Waiting for connection…'
              : oneTry
                ? 'Submit · one try'
                : guess
                  ? 'Save guess'
                  : 'Save answer'}
          </Button>
        </StickyBar>
      )}
      {offerChange && (
        <StickyBar>
          <Button size="xl" variant="neutral" className="w-full" onClick={startEditing}>
            <Pencil aria-hidden="true" /> Change answer
          </Button>
        </StickyBar>
      )}
    </Screen>
  )
}

/** Whether your answer can still be changed: a small icon and a word. */
function LockState({ submission, open }: { submission: MySubmission; open: boolean }) {
  if (submission.can_change)
    return (
      <span className="inline-flex items-center gap-1">
        <Pencil aria-hidden="true" className="size-4" /> Changeable
      </span>
    )
  if (submission.result === 'checking') return null
  return (
    <span className="inline-flex items-center gap-1">
      <Lock aria-hidden="true" className="size-4" /> {open ? 'Locked' : 'Final'}
    </span>
  )
}
