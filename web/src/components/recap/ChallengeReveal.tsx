import { ChevronDown, Lightbulb, Pencil, Trophy } from 'lucide-react'
import { useId, useState } from 'react'
import { KindIcon } from '@/components/KindIcon'
import { PhotoViewer } from '@/components/recap/PhotoViewer'
import { TeamDot } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import type { PublicChallenge, RecapEntry, TeamView } from '@/lib/api'
import { TONE, answerStatus } from '@/lib/challenges'
import { entryDetail, winLabel, winners, type Revealed } from '@/lib/recap'
import { cn } from '@/lib/utils'

/** How an entry did: "✓ Correct +3", "✗ Wrong", "Host check"… */
function EntryBadge({
  challenge,
  entry,
}: {
  challenge: PublicChallenge
  entry: RecapEntry
}) {
  const status = answerStatus(challenge, entry)
  return <Badge className={cn('text-sm', TONE[status.tone])}>{status.label}</Badge>
}

/** The right answer, big and yellow, with the catalogue item behind it (spans: it sits in a
 * button on the results list). */
export function AnswerStrip({ answer, item }: { answer: string; item?: string | null }) {
  return (
    <span className="block space-y-1">
      <span className="inline-flex max-w-full flex-wrap items-baseline gap-x-2 rounded-base border-3 border-border bg-main px-3 py-1.5 shadow-shadow">
        <span className="text-xs tracking-wide uppercase">Answer</span>
        <span className="text-lg leading-tight font-heading break-words">{answer}</span>
      </span>
      {item && item !== answer && <span className="block text-sm">{item}</span>}
    </span>
  )
}

/** Teams that won a compared challenge, as chips: "🏆 Red +5". */
function WinnerChips({ revealed, teams }: { revealed: Revealed; teams: TeamView[] }) {
  const won = winners(revealed.challenge, revealed.recap.entries)
  if (won.length === 0) return null
  const label = winLabel(revealed.challenge)
  return (
    <>
      {won.map((e) => {
        const team = teams.find((t) => t.id === e.team_id)
        const name = team?.name ?? 'A team'
        return (
          <span
            key={e.team_id}
            aria-label={`${label}: ${name}, ${e.points} points`}
            className="flex items-center gap-1 rounded-base border-2 border-border bg-secondary-background px-1.5 text-sm"
          >
            <Trophy aria-hidden="true" className="size-3.5" />
            {team && <TeamDot color={team.color} />}
            {name} +{e.points}
          </span>
        )
      })}
    </>
  )
}

function EntryRow({
  revealed,
  entry,
  team,
  focused,
  won,
  onPhotos,
}: {
  revealed: Revealed
  entry: RecapEntry
  team: TeamView
  focused: boolean
  won: boolean
  onPhotos: (title: string, urls: string[], labels: string[]) => void
}) {
  const { challenge } = revealed
  const detail = entryDetail(challenge, entry)
  const title = `${team.name} · Challenge ${revealed.number}`
  return (
    <li
      aria-current={focused ? 'true' : undefined}
      className={cn(
        'space-y-1.5 border-t-3 border-border py-3 pr-4 pl-3',
        focused && 'bg-main/25',
      )}
      style={{ borderLeft: `0.5rem solid ${team.color}` }}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 font-heading break-words">{team.name}</p>
        <EntryBadge challenge={challenge} entry={entry} />
      </div>
      {entry.answer !== null && (
        <p className="text-lg leading-snug font-heading break-words">“{entry.answer}”</p>
      )}
      {entry.found && <p className="break-words">{entry.found}</p>}
      {detail && <p className="text-sm font-heading">{detail}</p>}
      {entry.photo_urls.length > 0 && (
        <ul className="grid grid-cols-3 gap-2">
          {entry.photo_urls.map((url, i) => (
            <li key={url}>
              <button
                type="button"
                className="block aspect-square w-full overflow-hidden rounded-base border-3 border-border active:translate-x-boxShadowX active:translate-y-boxShadowY"
                aria-label={`Open ${team.name}'s photo${entry.photo_urls.length > 1 ? ` ${i + 1}` : ''}`}
                onClick={() => onPhotos(title, entry.photo_urls, challenge.photos)}
              >
                <img src={url} alt="" loading="lazy" className="size-full object-cover" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span>By {entry.player_name}</span>
        {won && (
          <span className="inline-flex items-center gap-1 font-heading">
            <Trophy aria-hidden="true" className="size-4" /> {winLabel(challenge)}
          </span>
        )}
        {entry.attempts > 1 && (
          <span className="inline-flex items-center gap-1">
            <Pencil aria-hidden="true" className="size-4" /> Changed {entry.attempts - 1}×
          </span>
        )}
        {entry.hint && (
          <span className="inline-flex items-center gap-1">
            <Lightbulb aria-hidden="true" className="size-4" /> Took the hint
          </span>
        )}
      </p>
    </li>
  )
}

/** Every team's entry (and the teams that didn't answer), with the hint if there was one. */
export function EntryList({
  revealed,
  teams,
  focusTeamId,
}: {
  revealed: Revealed
  teams: TeamView[]
  focusTeamId: string | null
}) {
  const [viewer, setViewer] = useState<{
    title: string
    urls: string[]
    labels: string[]
  } | null>(null)
  const { entries, hint } = revealed.recap
  const won = new Set(winners(revealed.challenge, entries).map((e) => e.team_id))
  const missing = teams.filter((t) => !entries.some((e) => e.team_id === t.id))
  return (
    <>
      <ul aria-label="Every team's answer">
        {entries.flatMap((entry) => {
          const team = teams.find((t) => t.id === entry.team_id)
          if (!team) return []
          return [
            <EntryRow
              key={entry.team_id}
              revealed={revealed}
              entry={entry}
              team={team}
              focused={team.id === focusTeamId}
              won={won.has(team.id)}
              onPhotos={(title, urls, labels) => setViewer({ title, urls, labels })}
            />,
          ]
        })}
        {missing.map((team) => (
          <li
            key={team.id}
            aria-current={team.id === focusTeamId ? 'true' : undefined}
            className={cn(
              'flex items-center justify-between gap-2 border-t-3 border-border py-3 pr-4 pl-3',
              team.id === focusTeamId && 'bg-main/25',
            )}
            style={{ borderLeft: `0.5rem solid ${team.color}` }}
          >
            <span className="font-heading">{team.name}</span>
            <span className="text-sm">No answer</span>
          </li>
        ))}
      </ul>
      {hint && (
        <p className="flex items-start gap-2 border-t-3 border-border bg-secondary-background p-4 text-sm">
          <Lightbulb aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            <span className="font-heading">Hint:</span> {hint}
          </span>
        </p>
      )}
      {viewer && (
        <PhotoViewer
          title={viewer.title}
          urls={viewer.urls}
          labels={viewer.labels}
          onClose={() => setViewer(null)}
        />
      )}
    </>
  )
}

/**
 * One revealed challenge: number, prompt, the answer and who won, then (tap to open) every
 * team's entry. `focusTeamId` highlights a team and shows its result on the closed card.
 */
export function ChallengeReveal({
  revealed,
  teams,
  focusTeamId,
  open,
  onToggle,
}: {
  revealed: Revealed
  teams: TeamView[]
  focusTeamId: string | null
  open: boolean
  onToggle: () => void
}) {
  const panelId = useId()
  const { challenge, number, recap } = revealed
  const focus = recap.entries.find((e) => e.team_id === focusTeamId)
  const focusTeam = teams.find((t) => t.id === focusTeamId)
  return (
    <Card className="gap-0 overflow-hidden py-0">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={onToggle}
        className="flex w-full gap-3 p-4 text-left active:bg-main/30"
      >
        <span className="flex w-9 shrink-0 flex-col items-center gap-2 border-r-3 border-border pr-3">
          <span className="text-2xl leading-none font-heading tabular-nums">
            {number}
          </span>
          <KindIcon kind={challenge.kind} />
        </span>
        <span className="min-w-0 flex-1 space-y-2">
          <span className={cn('block font-heading', !open && 'line-clamp-2')}>
            {challenge.prompt}
          </span>
          {recap.answer && <AnswerStrip answer={recap.answer} item={recap.answer_item} />}
          <span className="flex flex-wrap items-center gap-1.5">
            {focusTeam &&
              (focus ? (
                <EntryBadge challenge={challenge} entry={focus} />
              ) : (
                <Badge variant="neutral" className="text-sm">
                  No answer
                </Badge>
              ))}
            <WinnerChips revealed={revealed} teams={teams} />
          </span>
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn(
            'size-6 shrink-0 self-center transition-transform',
            open && 'rotate-180',
          )}
        />
      </button>
      <div id={panelId} hidden={!open}>
        {open && (
          <EntryList revealed={revealed} teams={teams} focusTeamId={focusTeamId} />
        )}
      </div>
    </Card>
  )
}
