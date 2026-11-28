import { useQuery } from '@tanstack/react-query'
import { Images } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Awards } from '@/components/recap/Awards'
import { Breakdown } from '@/components/recap/Breakdown'
import { ChallengeReveal } from '@/components/recap/ChallengeReveal'
import { Podium } from '@/components/recap/Podium'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { TeamDot } from '@/components/TeamChips'
import { Button, buttonVariants } from '@/components/ui/button'
import { recapQuery } from '@/lib/queries'
import { awards, breakdown, revealedChallenges } from '@/lib/recap'
import { useGameData } from '@/lib/useGameData'
import { cn } from '@/lib/utils'

/**
 * The answers and every team's entries for the rounds that are over. Once the game is over: the
 * podium, where the points came from, awards, and photos in the entries.
 */
export function Results() {
  const { gameId = '' } = useParams()
  const { hash } = useLocation()
  const { mine, game, board } = useGameData(gameId)
  const recap = useQuery(recapQuery(gameId))
  // null: "Everyone"; undefined: not chosen yet (your team, if you play).
  const [picked, setPicked] = useState<string | null | undefined>(undefined)
  const [open, setOpen] = useState<Set<string>>(new Set())
  const ready = Boolean(game.data && recap.data)

  // /results#round-<id> (from a round's "See the answers") scrolls to that round.
  useEffect(() => {
    if (!ready || !hash) return
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView?.()
  }, [ready, hash])

  const error = game.error ?? recap.error ?? board.error
  if (error) return <ErrorScreen title="Results" message={error.message} />
  if (!game.data || !recap.data || !board.data) return <Screen title="Results" />

  const { clock, teams, rounds } = game.data
  const finished = clock.phase === 'finished'
  const revealed = revealedChallenges(game.data, recap.data)
  const focus = picked === undefined ? (mine?.teamId ?? null) : picked
  const toggle = (id: string) =>
    setOpen((now) => {
      const next = new Set(now)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const allOpen = revealed.length > 0 && revealed.every((r) => open.has(r.challenge.id))

  return (
    <Screen
      title={finished ? 'Final results' : 'Results'}
      aside={!finished && <span className="font-heading">So far</span>}
    >
      {finished && <Podium teams={board.data.teams} myTeamId={mine?.teamId ?? null} />}
      {revealed.length === 0 ? (
        <p>The answers show up here when a round ends.</p>
      ) : (
        <>
          {clock.phase !== 'playing' && (
            <Breakdown
              rows={breakdown(game.data, recap.data, board.data)}
              rounds={rounds}
              adjustments={recap.data.adjustments}
              teams={teams}
            />
          )}
          {finished && <Awards awards={awards(game.data, revealed)} />}

          <section aria-labelledby="answers" className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 id="answers" className="text-xl">
                Answers
              </h2>
              <Button
                variant="neutral"
                onClick={() =>
                  setOpen(
                    allOpen ? new Set() : new Set(revealed.map((r) => r.challenge.id)),
                  )
                }
              >
                {allOpen ? 'Close all' : 'Open all'}
              </Button>
            </div>
            <div
              role="group"
              aria-label="Show results for"
              className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-2"
            >
              <FocusChip pressed={focus === null} onClick={() => setPicked(null)}>
                Everyone
              </FocusChip>
              {[...teams]
                .sort(
                  (a, b) => Number(b.id === mine?.teamId) - Number(a.id === mine?.teamId),
                )
                .map((t) => (
                  <FocusChip
                    key={t.id}
                    pressed={focus === t.id}
                    onClick={() => setPicked(t.id)}
                  >
                    <TeamDot color={t.color} />
                    {t.name}
                    {t.id === mine?.teamId && ' (you)'}
                  </FocusChip>
                ))}
            </div>
            {recap.data.rounds.map((r) => {
              const round = rounds.find((x) => x.id === r.round_id)
              const items = revealed.filter((x) => x.round.id === r.round_id)
              if (!round || items.length === 0) return null
              const focusPoints =
                focus === null
                  ? null
                  : items
                      .flatMap((x) => x.recap.entries)
                      .filter((e) => e.team_id === focus)
                      .reduce((sum, e) => sum + e.points, 0)
              return (
                <section
                  key={round.id}
                  id={`round-${round.id}`}
                  aria-label={round.title}
                  className="scroll-mt-24 space-y-3"
                >
                  <h3 className="flex items-baseline justify-between gap-2 text-lg">
                    <span>{round.title}</span>
                    {focusPoints !== null && (
                      <span className="text-sm tabular-nums">
                        {focusPoints} {focusPoints === 1 ? 'pt' : 'pts'}
                      </span>
                    )}
                  </h3>
                  <ul className="space-y-3">
                    {items.map((x) => (
                      <li key={x.challenge.id}>
                        <ChallengeReveal
                          revealed={x}
                          teams={teams}
                          focusTeamId={focus}
                          open={open.has(x.challenge.id)}
                          onToggle={() => toggle(x.challenge.id)}
                        />
                      </li>
                    ))}
                  </ul>
                </section>
              )
            })}
          </section>
        </>
      )}
      {finished && (
        <StickyBar aboveTabs>
          <Link
            to={`/g/${gameId}/gallery`}
            className={buttonVariants({ size: 'xl', className: 'w-full' })}
          >
            <Images aria-hidden="true" /> See all the photos
          </Link>
        </StickyBar>
      )}
    </Screen>
  )
}

function FocusChip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        'flex h-14 shrink-0 items-center gap-2 rounded-base border-3 border-border px-4 font-heading active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
        pressed ? 'bg-main shadow-none' : 'bg-secondary-background shadow-shadow',
      )}
    >
      {children}
    </button>
  )
}
