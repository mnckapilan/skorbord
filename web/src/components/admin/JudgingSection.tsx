import { useQuery } from '@tanstack/react-query'
import { CatalogueItemDetails } from '@/components/admin/CatalogueItemDetails'
import { TeamDot } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import type { AdminTeam, GameView, JudgedAnswer, ReviewDecision } from '@/lib/api'
import { reviewSubmission } from '@/lib/api'
import { judgingQuery } from '@/lib/queries'
import { useAdminAction } from '@/lib/useAdminAction'

const DECIDED_BY = {
  host: 'Host',
  model: 'Model',
  exact: 'Exact match',
  auto: 'Counts on upload',
  catalogue: 'Catalogue',
}
const VERDICT = {
  correct: 'says correct',
  incorrect: 'says incorrect',
  unsure: 'is unsure',
  error: 'failed',
}
const SOURCE = { model: 'Model', catalogue: 'Catalogue' }
const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })

/** Items needing a decision first, then everything else, newest first. */
function sortLog(log: JudgedAnswer[]) {
  const newest = [...log].sort((a, b) => b.created_at.localeCompare(a.created_at))
  return [
    ...newest.filter((a) => a.result === 'review'),
    ...newest.filter((a) => a.result !== 'review'),
  ]
}

function JudgeRow({
  entry,
  game,
  team,
  token,
}: {
  entry: JudgedAnswer
  game: GameView
  team: AdminTeam | undefined
  token: string
}) {
  const decide = useAdminAction((decision: ReviewDecision) =>
    reviewSubmission(game.id, token, entry.submission_id, decision),
  )
  const round = game.rounds.find((r) =>
    r.challenges.some((c) => c.id === entry.challenge_id),
  )
  const challenge = round?.challenges.find((c) => c.id === entry.challenge_id)
  const number = round && challenge ? round.challenges.indexOf(challenge) + 1 : null
  const byHost = entry.decided_by === 'host'
  // Every guess is in the running; how close it is decides the points, not a verdict.
  const guess = challenge?.type === 'guess'
  const decidedBy =
    guess && entry.decided_by === 'auto'
      ? 'Closest guess scores'
      : entry.decided_by
        ? DECIDED_BY[entry.decided_by]
        : 'Waiting'

  return (
    <Card>
      <CardContent className="space-y-2">
        <p className="flex items-center gap-2 font-heading">
          {team && <TeamDot color={team.color} />}
          {team?.name ?? 'Unknown team'}
        </p>
        <p className="truncate text-sm">
          Challenge {number ?? '?'}: {challenge?.prompt ?? entry.challenge_id}
        </p>
        {entry.photo_url ? (
          <div className="space-y-2">
            <ResultBadge result={entry.result} />
            {(entry.photo_urls.length ? entry.photo_urls : [entry.photo_url]).map(
              (url, i, all) => (
                <a
                  key={url}
                  href={url}
                  target="_blank"
                  rel="noreferrer"
                  className="block"
                >
                  {all.length > 1 && (
                    <span className="text-xs font-heading">
                      Photo {i + 1}
                      {challenge?.photos[i] ? `: ${challenge.photos[i]}` : ''}
                    </span>
                  )}
                  <img
                    src={url}
                    alt={`From ${team?.name ?? 'a team'}${all.length > 1 ? ` (photo ${i + 1})` : ''}`}
                    loading="lazy"
                    className="max-h-80 w-full rounded-base border-3 border-border object-contain"
                  />
                </a>
              ),
            )}
          </div>
        ) : (
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 text-xl font-heading break-words">{entry.answer}</p>
            <ResultBadge result={entry.result} guess={guess} />
          </div>
        )}
        <p className="text-sm">Answered by {entry.player_name}</p>
        {entry.verdict && (
          <p className="text-xs">
            {SOURCE[entry.source ?? 'model']} {VERDICT[entry.verdict]}
            {entry.reason && `: ${entry.reason}`}
          </p>
        )}
        {entry.item && (
          <div className="rounded-base border-2 border-border p-2">
            <p className="text-xs font-heading">In the catalogue</p>
            <CatalogueItemDetails item={entry.item} />
          </div>
        )}
        {typeof entry.price_gbp === 'number' && (
          <p className="text-sm font-heading">Counts at {gbp.format(entry.price_gbp)}</p>
        )}
        {typeof entry.value === 'number' && (
          <p className="text-sm font-heading">
            {challenge?.type === 'guess'
              ? `Answer: ${entry.value}`
              : `Saving: ${gbp.format(entry.value)}`}
          </p>
        )}
        <p className="text-sm">Decided by: {decidedBy}</p>
        <div className="flex gap-2">
          {/* A guess already counts: the host can only take it out of the running. */}
          {(!guess || (byHost && entry.result === 'correct')) && (
            <Button
              className="flex-1 px-3"
              variant={byHost && entry.result === 'correct' ? 'default' : 'neutral'}
              aria-pressed={byHost && entry.result === 'correct'}
              disabled={decide.isPending}
              onClick={() => decide.mutate('approved')}
            >
              Approve
            </Button>
          )}
          <Button
            className="flex-1 px-3"
            variant={byHost && entry.result === 'incorrect' ? 'default' : 'neutral'}
            aria-pressed={byHost && entry.result === 'incorrect'}
            disabled={decide.isPending}
            onClick={() => decide.mutate('rejected')}
          >
            Reject
          </Button>
          {byHost && (
            <Button
              className="px-3"
              variant="neutral"
              disabled={decide.isPending}
              onClick={() => decide.mutate('clear')}
            >
              Clear
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  )
}

/** How the answer counts right now, at a glance. */
function ResultBadge({
  result,
  guess = false,
}: {
  result: JudgedAnswer['result']
  guess?: boolean
}) {
  if (result === 'correct')
    return <Badge className="shrink-0">{guess ? 'In the running' : '✓ Counts'}</Badge>
  if (result === 'incorrect')
    return (
      <Badge variant="neutral" className="shrink-0">
        ✗ Wrong
      </Badge>
    )
  if (result === 'review')
    return <Badge className="shrink-0 bg-red-300">Check this</Badge>
  if (result === 'retake')
    return (
      <Badge variant="neutral" className="shrink-0">
        Retake asked
      </Badge>
    )
  return (
    <Badge variant="neutral" className="shrink-0">
      Checking…
    </Badge>
  )
}

/** The host's log of answers and photos: what needs a decision first, then the rest. */
export function JudgingSection({
  game,
  teams,
  token,
}: {
  game: GameView
  teams: AdminTeam[]
  token: string
}) {
  const log = useQuery(judgingQuery(game.id, token))
  const entries = sortLog(log.data ?? [])
  const toCheck = entries.filter((a) => a.result === 'review').length

  return (
    <section className="space-y-3" aria-labelledby="judging">
      <h2 id="judging" className="text-xl">
        {toCheck > 0 ? `Judging · ${toCheck} to check` : 'Judging'}
      </h2>
      {log.error && <p role="alert">{log.error.message}</p>}
      {log.isSuccess && entries.length === 0 && <p>No answers or photos yet.</p>}
      <ul className="space-y-3">
        {entries.map((entry) => (
          <li key={entry.submission_id}>
            <JudgeRow
              entry={entry}
              game={game}
              team={teams.find((t) => t.id === entry.team_id)}
              token={token}
            />
          </li>
        ))}
      </ul>
    </section>
  )
}
