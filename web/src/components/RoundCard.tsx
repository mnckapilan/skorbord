import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Countdown } from '@/components/Countdown'
import { TeamDot } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import type { GameView, PublicRound, TeamAnswer } from '@/lib/api'
import { answeredCount, type teamProgress } from '@/lib/challenges'

type Progress = ReturnType<typeof teamProgress>

/** The live round: big, highlighted, and the whole card opens it. */
export function RoundCard({
  game,
  round,
  progress,
  answers,
}: {
  game: GameView
  round: PublicRound
  progress: Progress | null
  answers: Map<string, TeamAnswer[]>
}) {
  return (
    <Link to={`/g/${game.id}/r/${round.id}`} className="group block">
      <Card className="bg-main text-main-foreground group-active:translate-x-boxShadowX group-active:translate-y-boxShadowY group-active:shadow-none">
        <CardContent className="space-y-3">
          <div className="flex items-center gap-2">
            <Badge>LIVE</Badge>
            {round.double_points && <Badge>x2</Badge>}
          </div>
          <h2 className="text-2xl">{round.title}</h2>
          <Countdown key={game.clock.deadline} clock={game.clock} gameId={game.id} />
          {progress && (
            <p className="font-heading">
              Your team: {progress.done} of {progress.total} done · +{progress.points}
            </p>
          )}
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
            {game.teams.map((team) => (
              <li key={team.id} className="flex items-center gap-1">
                <TeamDot color={team.color} />
                {team.name} {answeredCount(round, answers, team.id)}
              </li>
            ))}
          </ul>
          <span className="flex h-14 items-center justify-center gap-2 rounded-base border-3 border-border bg-brand text-lg font-heading text-brand-foreground">
            Open {round.title} <ArrowRight aria-hidden="true" strokeWidth={3} />
          </span>
        </CardContent>
      </Card>
    </Link>
  )
}
