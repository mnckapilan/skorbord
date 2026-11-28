import type {
  GameView,
  Leaderboard,
  PublicChallenge,
  PublicRound,
  Recap,
  RecapChallenge,
  RecapEntry,
  TeamScore,
  TeamView,
} from './api'
import { isCompared } from './challenges'

/** A revealed challenge with what the game knows about it: its round and number. */
export type Revealed = {
  round: PublicRound
  challenge: PublicChallenge
  number: number
  recap: RecapChallenge
}

/** Every revealed challenge, in game order (skipping any the content no longer has). */
export function revealedChallenges(game: GameView, recap: Recap): Revealed[] {
  return recap.rounds.flatMap((r) => {
    const round = game.rounds.find((x) => x.id === r.round_id)
    if (!round) return []
    return r.challenges.flatMap((rc) => {
      const challenge = round.challenges.find((c) => c.id === rc.challenge_id)
      if (!challenge) return []
      return [
        { round, challenge, number: round.challenges.indexOf(challenge) + 1, recap: rc },
      ]
    })
  })
}

/**
 * The entries that won a challenge where teams compete (closest guess, best price, first to
 * find): every entry with the most points. Empty when nobody scored or nothing is compared.
 */
export function winners(challenge: PublicChallenge, entries: RecapEntry[]): RecapEntry[] {
  if (!isCompared(challenge)) return []
  // A "race" where every place scores the same (e.g. 10) has no winner.
  const split = challenge.points_split
  if (split && Math.min(...split) === Math.max(...split)) return []
  const top = Math.max(0, ...entries.map((e) => e.points))
  return top > 0 ? entries.filter((e) => e.points === top && e.result === 'correct') : []
}

/** What winning a compared challenge is called: "First", "Closest", "Cheapest"… */
export function winLabel(challenge: PublicChallenge): string {
  if (challenge.type === 'guess') return 'Closest'
  if (challenge.type === 'price_hunt') {
    if (challenge.measure === 'saving') return 'Biggest saving'
    return challenge.rank === 'highest' ? 'Dearest' : 'Cheapest'
  }
  return 'First'
}

export type TeamBreakdown = {
  team: TeamView
  rank: number
  rounds: { roundId: string; points: number }[]
  hints: number // points lost to hints (positive number)
  host: number // net points from the host
  total: number
}

/** Where each team's points came from: per revealed round, hints and the host. */
export function breakdown(
  game: GameView,
  recap: Recap,
  board: Leaderboard,
): TeamBreakdown[] {
  return board.teams.flatMap((score) => {
    const team = game.teams.find((t) => t.id === score.team_id)
    if (!team) return []
    return [
      {
        team,
        rank: score.rank,
        rounds: recap.rounds
          .filter((r) => game.rounds.some((x) => x.id === r.round_id))
          .map((r) => ({
            roundId: r.round_id,
            points: r.challenges
              .flatMap((c) => c.entries)
              .filter((e) => e.team_id === team.id)
              .reduce((sum, e) => sum + e.points, 0),
          })),
        hints: score.hint_points,
        host: score.adjust_points,
        total: score.points,
      },
    ]
  })
}

export type Award = {
  id: string
  title: string
  /** Who won it: team names, or "Ann (Red)" for a player. */
  who: string
  /** Team colours to show next to it. */
  colors: string[]
  stat: string
}

const plural = (n: number, one: string, many = `${one}s`) =>
  `${n} ${n === 1 ? one : many}`

/** The best `score` among teams (ties share), or null if nobody got any. */
function best<T>(
  items: T[],
  score: (item: T) => number,
): { winners: T[]; value: number } | null {
  const value = Math.max(0, ...items.map(score))
  if (value <= 0) return null
  return { winners: items.filter((i) => score(i) === value), value }
}

/**
 * Fun end-of-game awards worked out from the revealed entries: who won the most races, the best
 * guessers and hunters, the player who scored most, the most persistent team, the hint lovers.
 */
export function awards(game: GameView, revealed: Revealed[]): Award[] {
  const teams = game.teams
  const teamEntries = (teamId: string, keep: (r: Revealed) => boolean = () => true) =>
    revealed
      .filter(keep)
      .flatMap((r) => r.recap.entries.filter((e) => e.team_id === teamId))
  const out: Award[] = []
  const teamAward = (
    id: string,
    title: string,
    score: (t: TeamView) => number,
    stat: (n: number) => string,
  ) => {
    const found = best(teams, score)
    if (!found) return
    out.push({
      id,
      title,
      who: found.winners.map((t) => t.name).join(' & '),
      colors: found.winners.map((t) => t.color),
      stat: stat(found.value),
    })
  }

  teamAward(
    'races',
    'Fastest finders',
    (t) =>
      revealed.filter(
        (r) =>
          r.challenge.points_split &&
          winners(r.challenge, r.recap.entries).some((e) => e.team_id === t.id),
      ).length,
    (n) => `First to ${plural(n, 'find')}`,
  )
  teamAward(
    'guesses',
    'Sharpest guessers',
    (t) =>
      teamEntries(t.id, (r) => r.challenge.type === 'guess').reduce(
        (sum, e) => sum + e.points,
        0,
      ),
    (n) => `${plural(n, 'pt')} from guesses`,
  )
  teamAward(
    'hunts',
    'Bargain hunters',
    (t) =>
      teamEntries(t.id, (r) => r.challenge.type === 'price_hunt').reduce(
        (sum, e) => sum + e.points,
        0,
      ),
    (n) => `${plural(n, 'pt')} from price hunts`,
  )

  // The player whose answers scored the most.
  const players = new Map<string, { name: string; team: TeamView; points: number }>()
  for (const t of teams) {
    for (const e of teamEntries(t.id)) {
      const key = `${t.id}:${e.player_name}`
      const p = players.get(key) ?? { name: e.player_name, team: t, points: 0 }
      p.points += e.points
      players.set(key, p)
    }
  }
  const mvp = best([...players.values()], (p) => p.points)
  if (mvp) {
    out.push({
      id: 'mvp',
      title: 'Most valuable player',
      who: mvp.winners.map((p) => `${p.name} (${p.team.name})`).join(' & '),
      colors: mvp.winners.map((p) => p.team.color),
      stat: plural(mvp.value, 'pt'),
    })
  }

  teamAward(
    'persistence',
    'Never gave up',
    (t) => teamEntries(t.id).reduce((sum, e) => sum + e.attempts - 1, 0),
    (n) => `Changed answers ${n}×`,
  )
  teamAward(
    'hints',
    'Hint lovers',
    (t) => teamEntries(t.id).filter((e) => e.hint).length,
    (n) => plural(n, 'hint'),
  )
  return out
}

const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })

/** "£0.50" */
export const money = (value: number) => gbp.format(value)

/** A distance as plainly as possible: 3, 0.5, 0.25. */
export const plain = (value: number) => String(Math.round(value * 100) / 100)

/** One line about an entry's number: "off by 20", "saves £300.00"… or null. */
export function entryDetail(
  challenge: PublicChallenge,
  entry: RecapEntry,
): string | null {
  if (challenge.type === 'guess' && entry.off_by != null) {
    return entry.off_by === 0 ? 'Spot on' : `Off by ${plain(entry.off_by)}`
  }
  if (
    challenge.type === 'price_hunt' &&
    challenge.measure === 'saving' &&
    entry.value != null
  ) {
    return `Saves ${money(entry.value)}`
  }
  return null
}

/** "Red wins!", or who tied for first. */
export function winnerHeadline(teams: TeamScore[]) {
  const first = teams.filter((t) => t.rank === 1)
  if (first.length === 0) return 'No teams played'
  if (first.length === 1) return `${first[0]!.name} wins!`
  return `It's a tie: ${first.map((t) => t.name).join(' & ')}!`
}

/** 1st, 2nd, 3rd, 4th… 11th, 12th, 13th, 21st. */
export function ordinal(n: number) {
  const s =
    n % 100 >= 11 && n % 100 <= 13
      ? 'th'
      : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th')
  return `${n}${s}`
}
