import { expect, it } from 'vitest'
import type { GameView, MySubmission, PublicChallenge } from './api'
import {
  answeredCount,
  answersByChallenge,
  isOpen,
  isPlayable,
  numberedChallenges,
  roundStatus,
  teamProgress,
} from './challenges'
import { gameView } from '@/test/utils'

const ch = (id: string, type = 'quiz'): PublicChallenge =>
  ({ id, type, kind: 'text', prompt: id }) as PublicChallenge
const rounds = ['a', 'b', 'c'].map((id) => ({
  id,
  title: id,
  minutes: 5,
  double_points: false,
  challenges: [ch(`${id}1`), ch(`${id}2`, 'guess')],
}))
const game = (clock: Record<string, unknown>) =>
  gameView({ rounds, clock: { ...gameView().clock, ...clock } }) as unknown as GameView
const statuses = (g: GameView) => g.rounds.map((r) => roundStatus(g, r.id))

it('derives round status from the clock', () => {
  expect(statuses(game({}))).toEqual(['upcoming', 'upcoming', 'upcoming'])
  expect(statuses(game({ phase: 'playing', round_id: 'b' }))).toEqual([
    'done',
    'live',
    'upcoming',
  ])
  expect(statuses(game({ phase: 'break', round_id: null, next_round_id: 'c' }))).toEqual([
    'done',
    'done',
    'upcoming',
  ])
  expect(statuses(game({ phase: 'break', round_id: null, next_round_id: null }))).toEqual(
    ['done', 'done', 'done'],
  )
  expect(statuses(game({ phase: 'finished', next_round_id: null }))).toEqual([
    'done',
    'done',
    'done',
  ])
})

it('only opens playable challenges of the live round', () => {
  const g = game({ phase: 'playing', round_id: 'a' })
  expect(isPlayable(ch('x'))).toBe(true)
  expect(isPlayable(ch('x', 'item'))).toBe(true)
  expect(isPlayable(ch('x', 'guess'))).toBe(false)
  expect(isOpen(g, g.rounds[0]!, g.rounds[0]!.challenges[0]!)).toBe(true)
  expect(isOpen(g, g.rounds[0]!, g.rounds[0]!.challenges[1]!)).toBe(false)
  expect(isOpen(g, g.rounds[1]!, g.rounds[1]!.challenges[0]!)).toBe(false)
})

it('sums team progress and groups answers', () => {
  const sub = (challenge_id: string, points: number) =>
    ({ challenge_id, points }) as Parameters<typeof teamProgress>[1][number]
  expect(teamProgress(rounds[0]!, [sub('a1', 2), sub('b1', 5)])).toEqual({
    done: 1,
    total: 2,
    points: 2,
  })
  const answers = answersByChallenge({
    teams: [],
    challenges: [
      { challenge_id: 'a1', answers: [{ team_id: 't1', result: 'correct', points: 1 }] },
    ],
  })
  expect(answeredCount(rounds[0]!, answers, 't1')).toBe(1)
  expect(answeredCount(rounds[0]!, answers, 't2')).toBe(0)
  expect(answersByChallenge(undefined).size).toBe(0)
})

it('numbers challenges by place in the round and sinks answered ones to the bottom', () => {
  const round = { ...rounds[0]!, challenges: [ch('x1'), ch('x2'), ch('x3'), ch('x4')] }
  const sub = (challenge_id: string) => ({ challenge_id }) as MySubmission
  const order = (subs: MySubmission[] = []) =>
    numberedChallenges(round, subs).map(({ c, number }) => `${number}:${c.id}`)
  expect(order()).toEqual(['1:x1', '2:x2', '3:x3', '4:x4'])
  expect(order([sub('x3'), sub('x1')])).toEqual(['2:x2', '4:x4', '1:x1', '3:x3'])
})
