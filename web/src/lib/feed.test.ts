import { describe as group, expect, it } from 'vitest'
import type { FeedEvent, GameView, Leaderboard } from './api'
import { describe, freshEvents, ordinal, soleLeader } from './feed'
import { gameView } from '@/test/utils'

const game = gameView({
  rounds: [
    {
      id: 'r1',
      title: 'Hunt',
      minutes: 30,
      double_points: false,
      challenges: [
        { id: 'q', type: 'quiz', kind: 'text', prompt: 'Q' },
        { id: 'race', type: 'first_correct', kind: 'photo', prompt: 'R' },
        { id: 'hunt', type: 'price_hunt', kind: 'photo', prompt: 'H' },
      ],
    },
  ],
  teams: [
    { id: 't1', name: 'Red', color: '#f00', players: [] },
    { id: 't2', name: 'Blue', color: '#00f', players: [] },
  ],
}) as unknown as GameView

const event = (over: Partial<FeedEvent>): FeedEvent => ({
  id: 'e',
  kind: 'correct',
  team_id: 't2',
  challenge_id: 'q',
  points: 20,
  place: null,
  reason: null,
  at: '2026-01-01T12:00:00Z',
  ...over,
})

const say = (over: Partial<FeedEvent>, me: string | null = 't1') => {
  const line = describe(event(over), game, me)
  return [line.title, line.detail]
}

group('describe', () => {
  it('says what another team did', () => {
    expect(say({})).toEqual(['Blue got #1 right', '+20 pts'])
    expect(say({ kind: 'race', challenge_id: 'race', points: 30, place: 1 })).toEqual([
      'Blue got #2 first',
      '+30 pts',
    ])
    expect(say({ kind: 'race', challenge_id: 'race', points: 20, place: 2 })).toEqual([
      'Blue was 2nd on #2',
      '+20 pts',
    ])
    expect(say({ kind: 'ranked', challenge_id: 'hunt', points: 50, place: 1 })).toEqual([
      'Blue leads #3',
      '50 pts for now',
    ])
    expect(say({ kind: 'ranked', challenge_id: 'hunt', points: 1, place: 3 })).toEqual([
      'Blue is 3rd on #3',
      '1 pt for now',
    ])
    expect(
      say({ kind: 'host', challenge_id: null, points: -10, reason: 'Misread tag' }),
    ).toEqual(['−10 pts from the host for Blue', 'Misread tag'])
  })

  it('speaks to your own team', () => {
    const line = describe(event({}), game, 't2')
    expect(line).toMatchObject({ title: 'You got #1 right', mine: true, color: '#00f' })
    expect(say({ kind: 'race', challenge_id: 'race', place: 2 }, 't2')[0]).toBe(
      'You were 2nd on #2',
    )
    expect(say({ kind: 'ranked', challenge_id: 'hunt', place: 1 }, 't2')[0]).toBe(
      'You lead #3',
    )
    expect(say({ kind: 'ranked', challenge_id: 'hunt', place: 2 }, 't2')[0]).toBe(
      'You are 2nd on #3',
    )
    expect(say({ kind: 'host', points: 1, reason: null }, 't2')).toEqual([
      '+1 pt from the host for you',
      '',
    ])
  })

  it('copes with teams and challenges it does not know', () => {
    const line = describe(event({ team_id: 'gone', challenge_id: 'old' }), game, null)
    expect(line).toMatchObject({ title: 'A team got a challenge right', color: '#000' })
    expect(say({ kind: 'race', place: null })[0]).toBe('Blue got #1 first')
  })
})

it('names places', () => {
  expect([1, 2, 3, 4, 11].map(ordinal)).toEqual(['1st', '2nd', '3rd', '4th', '11th'])
})

it('finds the team leading on its own', () => {
  const board = (ranks: [string, number, number][]): Leaderboard => ({
    teams: ranks.map(([team_id, points, rank]) => ({
      team_id,
      name: team_id,
      color: '#000',
      points,
      hint_points: 0,
      adjust_points: 0,
      rank,
    })),
    challenges: [],
  })
  expect(
    soleLeader(
      board([
        ['t1', 30, 1],
        ['t2', 20, 2],
      ]),
    ),
  ).toBe('t1')
  expect(
    soleLeader(
      board([
        ['t1', 30, 1],
        ['t2', 30, 1],
      ]),
    ),
  ).toBeNull()
  expect(soleLeader(board([['t1', 0, 1]]))).toBeNull()
  expect(soleLeader(board([]))).toBeNull()
})

it('picks out events not seen yet, oldest first', () => {
  const events = [event({ id: 'c' }), event({ id: 'b' }), event({ id: 'a' })]
  expect(freshEvents(events, new Set(['a'])).map((e) => e.id)).toEqual(['b', 'c'])
})
