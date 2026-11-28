import { useQuery } from '@tanstack/react-query'
import { AnswerStrip, EntryList } from '@/components/recap/ChallengeReveal'
import { Card, CardContent } from '@/components/ui/card'
import type { GameView } from '@/lib/api'
import { recapQuery } from '@/lib/queries'
import { revealedChallenges } from '@/lib/recap'

/**
 * On a challenge whose round is over: the answer and every team's entry. Renders `fallback`
 * (the plain "Other teams" list) until the results arrive, or if they can't be had.
 */
export function ChallengeAnswers({
  game,
  challengeId,
  myTeamId,
  fallback,
}: {
  game: GameView
  challengeId: string
  myTeamId: string | null
  fallback: React.ReactNode
}) {
  const recap = useQuery(recapQuery(game.id))
  const revealed = recap.data
    ? revealedChallenges(game, recap.data).find((r) => r.challenge.id === challengeId)
    : undefined
  if (!revealed) return fallback
  return (
    <section aria-labelledby="answers" className="space-y-2">
      <h2 id="answers" className="text-xl">
        Answers
      </h2>
      <Card className="gap-0 overflow-hidden py-0">
        {revealed.recap.answer && (
          <CardContent className="p-4">
            <AnswerStrip
              answer={revealed.recap.answer}
              item={revealed.recap.answer_item}
            />
          </CardContent>
        )}
        <EntryList revealed={revealed} teams={game.teams} focusTeamId={myTeamId} />
      </Card>
    </section>
  )
}
