import { describe, expect, it } from 'vitest'
import type { PublicChallenge } from './api'
import {
  awards,
  breakdown,
  entryDetail,
  money,
  ordinal,
  plain,
  revealedChallenges,
  winLabel,
  winnerHeadline,
  winners,
} from './recap'
import { board, entry, recap, recapGame } from '@/test/recap'

const game = recapGame()
const challenge = (over: Partial<PublicChallenge>): PublicChallenge => ({
  id: 'c',
  type: 'quiz',
  kind: 'text',
  prompt: 'p',
  photos: [],
  locks: 'never',
  reveal: 'now',
  ...over,
})

describe('revealedChallenges', () => {
  it('numbers challenges by their place and skips what the content lacks', () => {
    const out = revealedChallenges(game, recap())
    expect(out.map((r) => [r.challenge.id, r.number, r.round.id])).toEqual([
      ['q1', 1, 'r1'],
      ['g1', 2, 'r1'],
      ['h1', 3, 'r1'],
      ['f1', 4, 'r1'],
    ])
  })
})

describe('winners and labels', () => {
  it('only compared challenges have winners: every entry with the top points', () => {
    const quiz = challenge({ type: 'quiz' })
    expect(winners(quiz, [entry({ points: 3 })])).toEqual([])
    const guess = challenge({ type: 'guess' })
    const tied = [
      entry({ points: 3 }),
      entry({ team_id: 't2', points: 3 }),
      entry({ team_id: 't3', points: 1 }),
    ]
    expect(winners(guess, tied).map((e) => e.team_id)).toEqual(['t1', 't2'])
    expect(winners(guess, [entry({ points: 0 })])).toEqual([])
    expect(winners(guess, [])).toEqual([])
    // A "race" where every place scores the same has no winner.
    const even = challenge({ type: 'first_correct', points_split: [10] })
    expect(winners(even, [entry({ points: 10 })])).toEqual([])
    const race = challenge({ type: 'first_correct', points_split: [30, 20, 10] })
    const finished = [entry({ points: 30 }), entry({ points: 20 }), entry({ points: 10 })]
    expect(winners(race, finished)).toHaveLength(1)
    // A host-approved entry that isn't "correct" can't win.
    expect(winners(guess, [entry({ points: 3, result: 'review' })])).toEqual([])
  })

  it('names the win after the challenge', () => {
    expect(winLabel(challenge({ type: 'guess' }))).toBe('Closest')
    expect(winLabel(challenge({ type: 'price_hunt', rank: 'lowest' }))).toBe('Cheapest')
    expect(winLabel(challenge({ type: 'price_hunt', rank: 'highest' }))).toBe('Dearest')
    expect(winLabel(challenge({ type: 'price_hunt', measure: 'saving' }))).toBe(
      'Biggest saving',
    )
    expect(winLabel(challenge({ type: 'item', points_split: [30, 20, 10] }))).toBe(
      'First',
    )
  })
})

describe('breakdown', () => {
  it('adds up each revealed round, then hints, the host and the total', () => {
    const rows = breakdown(game, recap(), board())
    expect(
      rows.map((r) => [
        r.team.name,
        r.rounds.map((x) => x.points),
        r.hints,
        r.host,
        r.total,
      ]),
    ).toEqual([
      ['Red', [10], 0, 0, 10],
      ['Green', [1], 0, 2, 3],
      ['Blue', [3], 1, 0, 2],
    ])
  })

  it('skips teams the game no longer has', () => {
    const b = board()
    b.teams.push({ ...b.teams[0]!, team_id: 'gone' })
    expect(breakdown(game, recap(), b)).toHaveLength(3)
  })
})

describe('awards', () => {
  it('finds the best teams and player, sharing ties', () => {
    const out = awards(game, revealedChallenges(game, recap()))
    expect(out.map((a) => [a.id, a.who, a.stat])).toEqual([
      ['races', 'Red', 'First to 1 find'],
      ['guesses', 'Blue', '3 pts from guesses'],
      ['hunts', 'Red', '5 pts from price hunts'],
      ['mvp', 'Ann (Red)', '10 pts'],
      ['persistence', 'Red', 'Changed answers 2×'],
      ['hints', 'Blue', '1 hint'],
    ])
    expect(out[0]!.colors).toEqual(['#f00'])
  })

  it('leaves out awards nobody earned and shares the rest', () => {
    const r = recap({
      rounds: [
        {
          round_id: 'r1',
          challenges: [
            {
              challenge_id: 'g1',
              answer: '1',
              hint: null,
              entries: [entry({ points: 1 }), entry({ team_id: 't2', points: 1 })],
            },
          ],
        },
      ],
    })
    const out = awards(game, revealedChallenges(game, r))
    expect(out.map((a) => [a.id, a.who, a.stat])).toEqual([
      ['guesses', 'Red & Blue', '1 pt from guesses'],
      ['mvp', 'Ann (Red) & Ann (Blue)', '1 pt'],
    ])
    expect(awards(game, [])).toEqual([])
  })
})

describe('formatting', () => {
  it('describes guesses and savings', () => {
    const guess = challenge({ type: 'guess' })
    expect(entryDetail(guess, entry({ off_by: 0 }))).toBe('Spot on')
    expect(entryDetail(guess, entry({ off_by: 0.123 }))).toBe('Off by 0.12')
    expect(entryDetail(guess, entry())).toBeNull()
    const saving = challenge({ type: 'price_hunt', measure: 'saving' })
    expect(entryDetail(saving, entry({ value: 300 }))).toBe('Saves £300.00')
    expect(entryDetail(saving, entry())).toBeNull()
    expect(entryDetail(challenge({ type: 'quiz' }), entry({ value: 3 }))).toBeNull()
    expect(money(0.5)).toBe('£0.50')
    expect(plain(3)).toBe('3')
  })

  it('names the winner, or the tie', () => {
    const teams = board().teams
    expect(winnerHeadline(teams)).toBe('Red wins!')
    expect(winnerHeadline(teams.map((t) => ({ ...t, rank: 1 })))).toBe(
      "It's a tie: Red & Green & Blue!",
    )
    expect(winnerHeadline([])).toBe('No teams played')
  })

  it('writes ordinals', () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101].map(ordinal)).toEqual([
      '1st',
      '2nd',
      '3rd',
      '4th',
      '11th',
      '12th',
      '13th',
      '21st',
      '22nd',
      '23rd',
      '101st',
    ])
  })
})
