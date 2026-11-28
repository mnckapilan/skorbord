import type { FeedEvent, GameView, Leaderboard } from './api'

const ORDINALS = ['1st', '2nd', '3rd']
export const ordinal = (n: number) => ORDINALS[n - 1] ?? `${n}th`

const pts = (n: number) => `${n} ${Math.abs(n) === 1 ? 'pt' : 'pts'}`

/** "#3": a challenge's number in its round, as teams call it. */
function challengeLabel(game: GameView, challengeId: string | null | undefined) {
  for (const round of game.rounds) {
    const at = round.challenges.findIndex((c) => c.id === challengeId)
    if (at >= 0) return `#${at + 1}`
  }
  return 'a challenge'
}

export type FeedLine = {
  id: string
  /** The sentence: "Red got #2 first", "You lead #8". */
  title: string
  /** What it's worth: "+40 pts", "50 pts for now", or the host's reason. */
  detail: string
  color: string
  mine: boolean
}

/** A feed event as a sentence, from your team's point of view ("You…") when it's yours. */
export function describe(
  event: FeedEvent,
  game: GameView,
  myTeamId: string | null,
): FeedLine {
  const team = game.teams.find((t) => t.id === event.team_id)
  const mine = event.team_id === myTeamId
  const who = mine ? 'You' : (team?.name ?? 'A team')
  const n = challengeLabel(game, event.challenge_id)
  const place = event.place ?? 1
  const gained = `${event.points > 0 ? '+' : '−'}${pts(Math.abs(event.points))}`
  const line = (title: string, detail: string): FeedLine => ({
    id: event.id,
    title,
    detail,
    color: team?.color ?? '#000',
    mine,
  })
  switch (event.kind) {
    case 'correct':
      return line(`${who} got ${n} right`, gained)
    case 'race':
      return line(
        place === 1
          ? `${who} got ${n} first`
          : `${who} ${mine ? 'were' : 'was'} ${ordinal(place)} on ${n}`,
        gained,
      )
    case 'ranked':
      return line(
        place === 1
          ? `${who} ${mine ? 'lead' : 'leads'} ${n}`
          : `${who} ${mine ? 'are' : 'is'} ${ordinal(place)} on ${n}`,
        `${pts(event.points)} for now`,
      )
    case 'host':
      return line(`${gained} from the host for ${mine ? 'you' : who}`, event.reason ?? '')
  }
}

/** The team leading on its own, or null (nobody has scored, or the lead is shared). */
export function soleLeader(board: Leaderboard): string | null {
  const top = board.teams.filter((t) => t.rank === 1)
  return top.length === 1 && top[0]!.points > 0 ? top[0]!.team_id : null
}

/** Ids in `events` not in `seen`, in the order they happened (oldest first). */
export const freshEvents = (events: FeedEvent[], seen: Set<string>) =>
  events.filter((e) => !seen.has(e.id)).reverse()

/** More new events than this at once (e.g. back from the background) become one summary. */
export const BURST = 3
