import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { AnimatePresence, m } from 'motion/react'
import { useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { CountUp } from '@/components/motion/CountUp'
import { Screen } from '@/components/Screen'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useScoreChanges, type ScoreChange } from '@/lib/scoreChanges'
import { TeamDot } from '@/components/TeamChips'
import { describe } from '@/lib/feed'
import { feedQuery, gameQuery, leaderboardQuery } from '@/lib/queries'
import { getSession } from '@/lib/session'
import { cn } from '@/lib/utils'

/** How many feed events the board lists. */
const LATEST = 15

export function Board() {
  const { gameId = '' } = useParams()
  const game = useQuery(gameQuery(gameId))
  const board = useQuery(leaderboardQuery(gameId))
  const changes = useScoreChanges(board.data?.teams)
  const feed = useQuery(feedQuery(gameId))
  const mySession = getSession()
  const myTeamId = mySession?.gameId === gameId ? mySession.teamId : null

  const error = game.error ?? board.error
  if (error) return <ErrorScreen title="Board" message={error.message} />
  if (!game.data || !board.data) return <Screen title="Board" />

  const { teams } = board.data
  return (
    <Screen title="Board">
      {teams.length === 0 && <p>No teams yet. Scores will show up here.</p>}
      <ol className="space-y-4">
        {teams.map((t) => {
          const players = game.data.teams.find((x) => x.id === t.team_id)?.players ?? []
          const isMine = t.team_id === myTeamId
          const change = changes[t.team_id]
          return (
            <m.li
              key={t.team_id}
              layout
              transition={{ type: 'spring', stiffness: 380, damping: 30 }}
              aria-current={isMine ? 'true' : undefined}
              className="relative"
            >
              <Card className={cn(isMine && 'bg-main text-main-foreground')}>
                <CardHeader
                  className="flex items-center gap-4"
                  style={{ borderLeft: `1.5rem solid ${t.color}` }}
                >
                  <span className="flex flex-col items-center">
                    <span className="text-3xl font-heading tabular-nums">{t.rank}</span>
                    <RankMove change={change} />
                  </span>
                  <CardTitle className="flex-1 text-xl">
                    {t.name}
                    {isMine && ' (you)'}
                  </CardTitle>
                  <span className="relative flex flex-col items-end">
                    <CountUp
                      value={t.points}
                      className="text-4xl font-heading tabular-nums"
                    />
                    <PointsFloat change={change} />
                    {t.hint_points > 0 && (
                      <span className="text-xs">−{t.hint_points} for hints</span>
                    )}
                    {t.adjust_points !== 0 && (
                      <span className="text-xs">
                        {t.adjust_points > 0
                          ? `+${t.adjust_points}`
                          : `−${-t.adjust_points}`}{' '}
                        from the host
                      </span>
                    )}
                  </span>
                </CardHeader>
                {players.length > 0 && (
                  <CardContent>
                    <p className="text-sm">{players.map((p) => p.name).join(', ')}</p>
                  </CardContent>
                )}
              </Card>
            </m.li>
          )
        })}
      </ol>
      {feed.data && feed.data.events.length > 0 && (
        <section aria-labelledby="latest" className="mt-8 space-y-3">
          <h2 id="latest" className="text-xl">
            Latest
          </h2>
          <ul className="space-y-2">
            {feed.data.events.slice(0, LATEST).map((event) => {
              const line = describe(event, game.data, myTeamId)
              return (
                <li
                  key={line.id}
                  className="flex items-center gap-3 rounded-base border-3 border-border bg-secondary-background px-4 py-3"
                >
                  <TeamDot color={line.color} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-heading">{line.title}</span>
                    {line.detail && <span className="block text-sm">{line.detail}</span>}
                  </span>
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </Screen>
  )
}

/** "+3" rising off the score for a moment after it changes. */
function PointsFloat({ change }: { change: ScoreChange | undefined }) {
  return (
    <AnimatePresence>
      {change && change.points !== 0 && (
        <m.span
          key={change.key}
          aria-hidden="true"
          className={cn(
            'absolute -top-7 right-0 rounded-base border-2 border-border px-1.5 text-sm font-heading shadow-shadow',
            change.points > 0
              ? 'bg-main text-main-foreground'
              : 'bg-urgent text-brand-foreground',
          )}
          initial={{ y: 12, opacity: 0, scale: 0.6 }}
          animate={{ y: 0, opacity: 1, scale: 1 }}
          exit={{ y: -16, opacity: 0 }}
          transition={{ type: 'spring', stiffness: 500, damping: 22 }}
        >
          {change.points > 0 ? `+${change.points}` : `−${-change.points}`}
        </m.span>
      )}
    </AnimatePresence>
  )
}

/** ▲ or ▼ under the rank for a few seconds after a team moves. */
function RankMove({ change }: { change: ScoreChange | undefined }) {
  return (
    <AnimatePresence>
      {change && change.ranks !== 0 && (
        <m.span
          key={change.key}
          initial={{ scale: 0 }}
          animate={{ scale: 1 }}
          exit={{ scale: 0 }}
          aria-label={change.ranks > 0 ? 'Moved up' : 'Moved down'}
        >
          {change.ranks > 0 ? (
            <ArrowUp strokeWidth={3} className="size-5 text-green-700" />
          ) : (
            <ArrowDown strokeWidth={3} className="size-5 text-urgent" />
          )}
        </m.span>
      )}
    </AnimatePresence>
  )
}
