import type { GameView, Leaderboard, Recap, RecapEntry } from '@/lib/api'
import { gameView } from './utils'

/** A finished game: one round with a quiz, a guess, a price hunt and a race; three teams. */
export const recapGame = (clock: Record<string, unknown> = {}): GameView =>
  gameView({
    rounds: [
      {
        id: 'r1',
        title: 'Warm-up',
        minutes: 10,
        double_points: false,
        challenges: [
          { id: 'q1', type: 'quiz', kind: 'text', prompt: 'Which city?' },
          {
            id: 'g1',
            type: 'guess',
            kind: 'number',
            prompt: 'How many?',
            places: [3, 1],
          },
          {
            id: 'h1',
            type: 'price_hunt',
            kind: 'photo',
            prompt: 'Biggest saving',
            rank: 'highest',
            measure: 'saving',
            photos: ['Price tag', 'Proof'],
          },
          {
            id: 'f1',
            type: 'first_correct',
            kind: 'photo',
            prompt: 'Snap a hat',
            points_split: [3, 1],
          },
        ],
      },
      { id: 'r2', title: 'Finale', minutes: 10, double_points: false, challenges: [] },
    ],
    teams: [
      { id: 't1', name: 'Red', color: '#f00', players: [{ id: 'p1', name: 'Ann' }] },
      { id: 't2', name: 'Blue', color: '#00f', players: [{ id: 'p2', name: 'Bo' }] },
      { id: 't3', name: 'Green', color: '#0f0', players: [] },
    ],
    clock: {
      phase: 'finished',
      round_id: 'r2',
      round_started_at: null,
      deadline: null,
      next_round_id: null,
      server_now: '2026-01-01T13:00:00Z',
      ...clock,
    },
  }) as unknown as GameView

export const entry = (over: Partial<RecapEntry> = {}): RecapEntry => ({
  team_id: 't1',
  player_name: 'Ann',
  answer: null,
  photo_urls: [],
  found: null,
  value: null,
  off_by: null,
  result: 'correct',
  points: 1,
  attempts: 1,
  hint: false,
  created_at: '2026-01-01T12:01:00Z',
  ...over,
})

export const recap = (over: Partial<Recap> = {}): Recap => ({
  rounds: [
    {
      round_id: 'r1',
      challenges: [
        {
          challenge_id: 'q1',
          answer: 'Gothenburg',
          answer_item: null,
          hint: 'In Sweden',
          entries: [
            entry({ answer: 'Gothenburg', attempts: 3 }),
            entry({
              team_id: 't2',
              player_name: 'Bo',
              answer: 'Stockholm',
              result: 'incorrect',
              points: 0,
              hint: true,
            }),
          ],
        },
        {
          challenge_id: 'g1',
          answer: '100',
          answer_item: 'BILLY Bookcase · £55.00',
          hint: null,
          entries: [
            entry({
              team_id: 't2',
              player_name: 'Bo',
              answer: '100',
              points: 3,
              off_by: 0,
            }),
            entry({ answer: '120', points: 1, off_by: 20 }),
            entry({
              team_id: 't3',
              player_name: 'Cy',
              answer: '7',
              points: 0,
              off_by: 93,
            }),
          ],
        },
        {
          challenge_id: 'h1',
          answer: null,
          hint: null,
          entries: [
            entry({
              found: 'SEGERÖN Table · £415.00',
              value: 300,
              points: 5,
              photo_urls: ['/photos/a.jpg', '/photos/b.jpg'],
            }),
          ],
        },
        {
          challenge_id: 'f1',
          answer: null,
          hint: null,
          entries: [
            entry({ points: 3, photo_urls: ['/photos/hat.jpg'] }),
            entry({ team_id: 't3', player_name: 'Cy', points: 1 }),
          ],
        },
        { challenge_id: 'gone', answer: 'x', hint: null, entries: [] },
      ],
    },
    { round_id: 'old-round', challenges: [] },
  ],
  adjustments: [
    {
      id: 'a1',
      team_id: 't3',
      points: 2,
      reason: 'Best selfie',
      created_at: '2026-01-01T12:30:00Z',
    },
  ],
  photos: true,
  ...over,
})

export const board = (): Leaderboard => ({
  teams: [
    {
      team_id: 't1',
      name: 'Red',
      color: '#f00',
      points: 10,
      hint_points: 0,
      adjust_points: 0,
      rank: 1,
    },
    {
      team_id: 't3',
      name: 'Green',
      color: '#0f0',
      points: 3,
      hint_points: 0,
      adjust_points: 2,
      rank: 2,
    },
    {
      team_id: 't2',
      name: 'Blue',
      color: '#00f',
      points: 2,
      hint_points: 1,
      adjust_points: 0,
      rank: 3,
    },
  ],
  challenges: [],
})
