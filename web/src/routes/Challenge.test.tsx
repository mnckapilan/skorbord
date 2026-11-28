import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { resizePhoto } from '@/lib/photo'
import { setSession } from '@/lib/session'
import {
  FakeXHR,
  gameView,
  jsonResponse,
  mockApi,
  renderApp,
  stubXHR,
} from '@/test/utils'

vi.mock('@/lib/photo', () => ({ resizePhoto: vi.fn() }))

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1' }
const playing = {
  phase: 'playing',
  round_id: 'r1',
  round_started_at: '2026-01-01T12:00:00Z',
  deadline: '2026-01-01T12:10:00Z',
  next_round_id: 'r2',
  server_now: '2026-01-01T12:00:00Z',
}
const quiz = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  type: 'quiz',
  kind: 'text',
  prompt: `Question ${id}`,
  ...over,
})
const rounds = [
  {
    id: 'r1',
    title: 'Warm-up',
    minutes: 10,
    double_points: true,
    challenges: [
      quiz('q1'),
      quiz('q2'),
      quiz('q3', { points: 3 }),
      {
        id: 'c4',
        type: 'guess',
        kind: 'number',
        prompt: 'Guess the price',
        places: [3, 1],
      },
      {
        id: 'c5',
        type: 'first_correct',
        kind: 'photo',
        prompt: 'Snap a hat',
        points_split: [30, 20, 10],
      },
    ],
  },
  { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
]
const teams3 = [
  { id: 't1', name: 'Red', color: '#f00', players: [{ id: 'p1', name: 'Ann' }] },
  { id: 't2', name: 'Blue', color: '#00f', players: [] },
  { id: 't3', name: 'Green', color: '#0f0', players: [] },
  { id: 't4', name: 'Pink', color: '#f0f', players: [] },
]
const sub = (challenge_id: string, result: string, points: number, answer = 'x') => ({
  id: `s-${challenge_id}`,
  challenge_id,
  answer,
  photo_url: null,
  photo_urls: [] as string[],
  can_change: false,
  attempts: 1,
  player_id: 'p2',
  player_name: 'Bo',
  result,
  points,
  created_at: '2026-01-01T12:01:00Z',
})

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

const game = (clock: Record<string, unknown> = playing) =>
  gameView({ rounds, teams: teams3, clock: { ...gameView().clock, ...clock } })

it('submits an answer and shows the result', async () => {
  setSession(session)
  let submitted = false
  const calls = mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () =>
      submitted ? [sub('q1', 'correct', 2, 'Aisle 7')] : [],
    'POST /api/submissions': () => {
      submitted = true
      return jsonResponse(sub('q1', 'correct', 2, 'Aisle 7'), { status: 201 })
    },
  })
  renderApp(<App />, '/g/g1/c/q1')
  const button = await screen.findByRole('button', { name: 'Save answer' })
  expect(button).toBeDisabled()
  const rules = screen.getByRole('list', { name: 'Answer rules' })
  expect(within(rules).getByText('Changeable')).toBeInTheDocument()
  expect(within(rules).getByText('Checked at once')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Your answer'), '  Aisle 7 ')
  await userEvent.click(button)
  expect(await screen.findByText('Your answer')).toBeInTheDocument()
  expect(screen.getByText('Aisle 7')).toBeInTheDocument()
  expect(screen.getByText('✓ Correct +2')).toBeInTheDocument()
  expect(screen.getByText('By Bo')).toBeInTheDocument()
  expect(screen.getByText('Locked')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save answer' })).not.toBeInTheDocument()
  const post = calls.find((c) => c.method === 'POST')!
  expect(post.body).toEqual({
    challenge_id: 'q1',
    answer: 'Aisle 7',
    request_id: expect.any(String) as unknown,
  })
  expect(post.headers.get('Authorization')).toBe('Bearer ptok')
  expect(await screen.findByText('Answer saved')).toBeInTheDocument()
})

it('shows the server detail when a teammate answered first, then their answer', async () => {
  setSession(session)
  let taken = false
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => (taken ? [sub('q1', 'incorrect', 0, 'Nope')] : []),
    'POST /api/submissions': () => {
      taken = true
      return jsonResponse({ detail: 'Your team already answered this.' }, { status: 409 })
    },
  })
  renderApp(<App />, '/g/g1/c/q1')
  await userEvent.type(await screen.findByLabelText('Your answer'), 'Late')
  await userEvent.click(screen.getByRole('button', { name: 'Save answer' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Your team already answered this.',
  )
  expect(await screen.findByText('Nope')).toBeInTheDocument()
  expect(screen.getByText('✗ Wrong')).toBeInTheDocument()
})

it('shows the answer and every team once the round is over', async () => {
  setSession(session)
  const finished = { ...playing, phase: 'finished', next_round_id: null }
  mockApi({
    'GET /api/games/g1': () => game(finished),
    'GET /api/me/submissions': () => [sub('q1', 'correct', 2, 'Aisle 7')],
    'GET /api/games/g1/recap': () => ({
      rounds: [
        {
          round_id: 'r1',
          challenges: [
            {
              challenge_id: 'q1',
              answer: 'Aisle 7',
              answer_item: 'BILLY Bookcase · £55.00',
              hint: null,
              entries: [
                {
                  team_id: 't1',
                  player_name: 'Bo',
                  answer: 'Aisle 7',
                  photo_urls: [],
                  result: 'correct',
                  points: 2,
                  attempts: 1,
                  hint: false,
                  created_at: '2026-01-01T12:01:00Z',
                },
              ],
            },
          ],
        },
      ],
      adjustments: [],
      photos: true,
    }),
  })
  renderApp(<App />, '/g/g1/c/q1')
  const answers = await screen.findByRole('region', { name: 'Answers' })
  expect(within(answers).getByText('BILLY Bookcase · £55.00')).toBeInTheDocument()
  const rows = within(answers).getAllByRole('listitem')
  expect(rows[0]).toHaveAttribute('aria-current', 'true')
  expect(rows.map((r) => r.textContent)).toEqual([
    'Red✓ Correct +2“Aisle 7”By Bo',
    'BlueNo answer',
    'GreenNo answer',
    'PinkNo answer',
  ])
  expect(screen.queryByRole('heading', { name: 'Other teams' })).not.toBeInTheDocument()
})

it('keeps the plain other-teams list until the answers load, or for a missing one', async () => {
  const finished = { ...playing, phase: 'finished', next_round_id: null }
  mockApi({
    'GET /api/games/g1': () => game(finished),
    'GET /api/games/g1/recap': () => ({ rounds: [], adjustments: [], photos: true }),
  })
  renderApp(<App />, '/g/g1/c/q2')
  expect(await screen.findByRole('heading', { name: 'Other teams' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Answers' })).not.toBeInTheDocument()
})

it('is read-only for non-players', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText(/join link/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save answer' })).not.toBeInTheDocument()
})

it('says when a challenge is closed or missing', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game({ phase: 'break', round_id: null }),
    'GET /api/me/submissions': () => [],
  })
  const { unmount } = renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText("This challenge isn't open.")).toBeInTheDocument()
  unmount()
  renderApp(<App />, '/g/g1/c/nope')
  expect(await screen.findByRole('alert')).toHaveTextContent('no such challenge')
})

it('links back to the round, shows the countdown and what other teams did', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/games/g1/leaderboard': () => ({
      teams: [],
      challenges: [
        {
          challenge_id: 'q1',
          answers: [
            { team_id: 't2', result: 'correct', points: 2 },
            { team_id: 't3', result: 'incorrect', points: 0 },
          ],
        },
      ],
    }),
    'GET /api/me/submissions': () => [],
  })
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByRole('link', { name: 'Back to Warm-up' })).toHaveAttribute(
    'href',
    '/g/g1/r/r1',
  )
  expect(screen.getByRole('heading', { name: 'Challenge 1' })).toBeInTheDocument()
  expect(screen.getByRole('timer')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Text answer' })).toBeInTheDocument()
  const others = screen.getByRole('region', { name: 'Other teams' })
  expect(within(others).getByText('✓ correct')).toBeInTheDocument()
  expect(within(others).getByText('✗ wrong')).toBeInTheDocument()
  expect(within(others).queryByText('Red')).not.toBeInTheDocument()
  expect(within(others).getAllByText('Not yet')).toHaveLength(1)
})

describe('photo challenges', () => {
  const photoSub = (result = 'correct', points = 2) => ({
    ...sub('c5', result, points),
    answer: null,
    photo_url: '/photos/abc.jpg',
    photo_urls: ['/photos/abc.jpg'],
  })

  const revoke = vi.fn()

  beforeEach(() => {
    revoke.mockReset()
    setSession(session)
    stubXHR()
    vi.mocked(resizePhoto).mockReset()
    let n = 0
    // jsdom has no object URLs.
    URL.createObjectURL = () => `blob:${++n}`
    URL.revokeObjectURL = revoke
  })

  const pick = async () => {
    const file = new File(['raw'], 'raw.heic', { type: 'image/heic' })
    await userEvent.upload(screen.getByTestId('photo-input'), file)
  }

  it('takes, previews and uploads a photo with progress', async () => {
    const small = new Blob(['small'], { type: 'image/jpeg' })
    vi.mocked(resizePhoto).mockResolvedValue(small)
    let uploaded = false
    mockApi({
      'GET /api/games/g1': () => game(),
      'GET /api/me/submissions': () => (uploaded ? [photoSub()] : []),
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByRole('button', { name: 'Take photo' })).toBeEnabled()
    expect(screen.getByRole('img', { name: 'Photo challenge' })).toBeInTheDocument()
    expect(screen.getByText('1st 30 · 2nd 20 · then 10 (x2)')).toBeInTheDocument()
    const input = screen.getByTestId('photo-input')
    expect(input).toHaveAttribute('accept', 'image/*')
    expect(input).toHaveAttribute('capture', 'environment')
    await pick()
    expect(resizePhoto).toHaveBeenCalledOnce()
    expect(
      await screen.findByRole('img', { name: 'What you took, ready to send' }),
    ).toHaveAttribute('src', 'blob:1')
    await userEvent.click(screen.getByRole('button', { name: 'Send photo' }))
    const xhr = FakeXHR.last!
    expect(xhr.url).toBe('/api/submissions/photo')
    expect(xhr.headers.Authorization).toBe('Bearer ptok')
    expect(xhr.body?.get('challenge_id')).toBe('c5')
    expect(xhr.body?.get('photo')).toBeInstanceOf(Blob)
    act(() => xhr.progress(40, 100))
    expect(screen.getByRole('button', { name: 'Uploading… 40%' })).toBeDisabled()
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '40')
    uploaded = true
    act(() => xhr.respond(201, photoSub()))
    expect(
      await screen.findByRole('img', { name: "Your team's answer" }),
    ).toHaveAttribute('src', '/photos/abc.jpg')
    expect(screen.getByText('Your photo')).toBeInTheDocument()
    expect(screen.getByText('✓ Correct +2')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Send photo|Take photo/ })).toBeNull()
  })

  it('takes several labelled photos in order and sends them together', async () => {
    vi.mocked(resizePhoto)
      .mockResolvedValueOnce(new Blob(['tag']))
      .mockResolvedValueOnce(new Blob(['sit']))
      .mockResolvedValueOnce(new Blob(['tag2']))
    const seat = {
      id: 'c8',
      type: 'price_hunt',
      kind: 'photo',
      prompt: 'Dearest seat',
      rank: 'highest',
      photos: ['Price tag', 'Teammate sitting on it'],
    }
    let uploaded = false
    const both = {
      ...sub('c8', 'correct', 5),
      answer: null,
      photo_url: '/photos/a.jpg',
      photo_urls: ['/photos/a.jpg', '/photos/b.jpg'],
    }
    mockApi({
      'GET /api/games/g1': () =>
        gameView({ rounds: [{ ...rounds[0]!, challenges: [seat] }], clock: playing }),
      'GET /api/me/submissions': () => (uploaded ? [both] : []),
    })
    renderApp(<App />, '/g/g1/c/c8')
    expect(
      await screen.findByText('Photo 2 of 2: Teammate sitting on it'),
    ).toBeInTheDocument()
    await userEvent.click(
      screen.getByRole('button', { name: /Tap to take photo 1 of 2: Price tag/ }),
    )
    await pick()
    expect(
      await screen.findByRole('img', { name: 'Photo 1 of 2: Price tag' }),
    ).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Take photo 2' }))
    await pick()
    await screen.findByRole('img', { name: 'Photo 2 of 2: Teammate sitting on it' })
    // Retaking one photo keeps the other.
    await userEvent.click(screen.getByRole('button', { name: 'Retake photo 1' }))
    await pick()
    await userEvent.click(await screen.findByRole('button', { name: 'Send photos' }))
    const parts = FakeXHR.last!.body!.getAll('photo')
    expect(parts).toHaveLength(2)
    expect(await (parts[0] as Blob).text()).toBe('tag2')
    expect(await (parts[1] as Blob).text()).toBe('sit')
    uploaded = true
    act(() => FakeXHR.last!.respond(201, both))
    expect(await screen.findByText('Photos sent')).toBeInTheDocument()
    expect(
      await screen.findByRole('img', {
        name: "Your team's photo 2: Teammate sitting on it",
      }),
    ).toHaveAttribute('src', '/photos/b.jpg')
    expect(screen.getByText('Your photos')).toBeInTheDocument()
  })

  it('keeps the photo after a failed upload so it can be retried', async () => {
    vi.mocked(resizePhoto).mockResolvedValue(new Blob(['small']))
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    renderApp(<App />, '/g/g1/c/c5')
    await screen.findByRole('button', { name: 'Take photo' })
    await pick()
    await userEvent.click(await screen.findByRole('button', { name: 'Send photo' }))
    act(() => FakeXHR.last!.fail())
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "No connection, so we can't tell whether your photo got through.",
    )
    const first = FakeXHR.last
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(FakeXHR.last).not.toBe(first)
    act(() => FakeXHR.last!.respond(409, { detail: "This challenge isn't open." }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "This challenge isn't open.",
    )
  })

  it('can retake before sending, and revokes the old preview', async () => {
    vi.mocked(resizePhoto).mockResolvedValue(new Blob(['small']))
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    const { unmount } = renderApp(<App />, '/g/g1/c/c5')
    await screen.findByRole('button', { name: 'Take photo' })
    await pick()
    await screen.findByRole('button', { name: 'Retake' })
    await pick()
    expect(
      await screen.findByRole('img', { name: 'What you took, ready to send' }),
    ).toHaveAttribute('src', 'blob:2')
    expect(revoke).toHaveBeenCalledWith('blob:1')
    unmount()
    expect(revoke).toHaveBeenCalledWith('blob:2')
  })

  it('says so when the photo cannot be read', async () => {
    vi.mocked(resizePhoto).mockRejectedValue(new Error('Bad photo'))
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    renderApp(<App />, '/g/g1/c/c5')
    await screen.findByRole('button', { name: 'Take photo' })
    await pick()
    expect(await screen.findByRole('alert')).toHaveTextContent('Bad photo')
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled()
  })

  it('falls back to a generic message for odd failures', async () => {
    vi.mocked(resizePhoto).mockRejectedValue('nope')
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    renderApp(<App />, '/g/g1/c/c5')
    await screen.findByRole('button', { name: 'Take photo' })
    await pick()
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Couldn't read that photo.",
    )
  })

  it('ignores an empty pick', async () => {
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    renderApp(<App />, '/g/g1/c/c5')
    await screen.findByRole('button', { name: 'Take photo' })
    fireEvent.change(screen.getByTestId('photo-input'), { target: { files: [] } })
    expect(resizePhoto).not.toHaveBeenCalled()
  })

  it('opens the camera from the button and the placeholder', async () => {
    mockApi({ 'GET /api/games/g1': () => game(), 'GET /api/me/submissions': () => [] })
    renderApp(<App />, '/g/g1/c/c5')
    const click = vi.spyOn(HTMLInputElement.prototype, 'click')
    await userEvent.click(await screen.findByRole('button', { name: 'Take photo' }))
    await userEvent.click(screen.getByRole('button', { name: 'Tap to take a photo' }))
    expect(click).toHaveBeenCalledTimes(2)
  })

  it('offers another photo after the host rejects one', async () => {
    vi.mocked(resizePhoto).mockResolvedValue(new Blob(['small']))
    mockApi({
      'GET /api/games/g1': () => game(),
      'GET /api/me/submissions': () => [
        { ...photoSub('incorrect', 0), can_change: true },
      ],
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByText('✗ Wrong')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: "Your team's answer" })).toBeInTheDocument()
    expect(screen.getByText('New photo')).toBeInTheDocument()
    await pick()
    await userEvent.click(await screen.findByRole('button', { name: 'Send photo' }))
    expect(FakeXHR.last!.body?.get('challenge_id')).toBe('c5')
  })

  it('shows a host-check photo', async () => {
    mockApi({
      'GET /api/games/g1': () => game(),
      'GET /api/me/submissions': () => [photoSub('review', 0)],
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByText('Host check')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: "Your team's answer" })).toBeInTheDocument()
  })

  it('says the photo is being checked', async () => {
    mockApi({
      'GET /api/games/g1': () => game(),
      'GET /api/me/submissions': () => [photoSub('checking', 0)],
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByText('Checking…')).toBeInTheDocument()
  })
})

it('saves a guess, hides the result till the end, and lets you change it', async () => {
  setSession(session)
  let guesses: string[] = []
  const saved = (answer: string) => ({
    ...sub('c4', 'hidden', 0, answer),
    can_change: true,
    attempts: guesses.length,
  })
  const calls = mockApi({
    'GET /api/games/g1': () =>
      gameView({
        rounds: [
          {
            ...rounds[0]!,
            challenges: [
              {
                id: 'c4',
                type: 'guess',
                kind: 'number',
                prompt: 'Guess the price',
                places: [3, 1],
                reveal: 'end',
              },
            ],
          },
        ],
        teams: teams3,
        clock: playing,
      }),
    'GET /api/me/submissions': () => (guesses.length ? [saved(guesses.at(-1)!)] : []),
    'POST /api/submissions': (init) => {
      const { answer } = JSON.parse(init.body as string) as { answer: string }
      guesses = [...guesses, answer]
      return jsonResponse(saved(guesses.at(-1)!), { status: 201 })
    },
  })
  renderApp(<App />, '/g/g1/c/c4')
  const input = await screen.findByLabelText('Your guess')
  expect(input).toHaveAttribute('inputmode', 'decimal')
  expect(screen.getByText('Up to', { exact: false })).toHaveTextContent('up to 6 pts')
  expect(screen.getByText('Closest: 3 pts · next: 1')).toBeInTheDocument()
  expect(screen.getByText('Result at the end')).toBeInTheDocument()
  await userEvent.type(input, '12')
  await userEvent.click(screen.getByRole('button', { name: 'Save guess' }))
  expect(await screen.findByText('Your guess')).toBeInTheDocument()
  expect(screen.getByText('Saved')).toBeInTheDocument()
  expect(screen.queryByText(/✓|✗/)).toBeNull()
  // Change it: the input starts with the current guess.
  await userEvent.click(screen.getByRole('button', { name: 'Change answer' }))
  const again = screen.getByLabelText('New guess')
  expect(again).toHaveValue('12')
  await userEvent.clear(again)
  await userEvent.type(again, '15')
  await userEvent.click(screen.getByRole('button', { name: 'Save guess' }))
  expect(await screen.findByText('15')).toBeInTheDocument()
  expect(screen.getByText('Changed 1×')).toBeInTheDocument()
  expect(calls.filter((c) => c.method === 'POST').map((c) => c.body)).toEqual([
    { challenge_id: 'c4', answer: '12', request_id: expect.any(String) as unknown },
    { challenge_id: 'c4', answer: '15', request_id: expect.any(String) as unknown },
  ])
  const [a, b] = calls
    .filter((c) => c.method === 'POST')
    .map((c) => c.body as { request_id: string })
  expect(a?.request_id).not.toBe(b?.request_id) // a new answer is a new send
})

it('can keep the current answer instead of changing it', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => [
      { ...sub('q1', 'hidden', 0, 'Aisle 7'), can_change: true },
    ],
  })
  renderApp(<App />, '/g/g1/c/q1')
  await userEvent.click(await screen.findByRole('button', { name: 'Change answer' }))
  await userEvent.click(screen.getByRole('button', { name: 'Keep current answer' }))
  expect(screen.queryByLabelText('New answer')).toBeNull()
})

it('shows how a revealed guess did', async () => {
  setSession(session)
  mockApi({
    'GET /api/games/g1': () => game({ phase: 'finished', next_round_id: null }),
    'GET /api/me/submissions': () => [
      sub('c4', 'correct', 6, '40'),
      sub('q1', 'correct', 0),
    ],
  })
  renderApp(<App />, '/g/g1/c/c4')
  expect(await screen.findByText('✓ Correct +6')).toBeInTheDocument()
  expect(screen.getByText('Final')).toBeInTheDocument()
})

it('says when a guess was not the closest, and a one-try answer is marked', async () => {
  setSession(session)
  const once = quiz('o1', { locks: 'on_submit' })
  mockApi({
    'GET /api/games/g1': () =>
      gameView({
        rounds: [{ ...rounds[0]!, challenges: [rounds[0]!.challenges[3], once] }],
        teams: teams3,
        clock: playing,
      }),
    'GET /api/me/submissions': () => [sub('c4', 'correct', 0, '1')],
  })
  renderApp(<App />, '/g/g1/c/c4')
  expect(await screen.findByText('✗ Not closest')).toBeInTheDocument()
  renderApp(<App />, '/g/g1/c/o1')
  expect(await screen.findByRole('button', { name: 'Submit · one try' })).toBeDisabled()
  expect(screen.getAllByText('One try').length).toBeGreaterThan(0)
})

it('shows a disabled number stub for number answers that are not guesses', async () => {
  const tower = { id: 'c7', type: 'best_by_deadline', kind: 'number', prompt: 'Tallest' }
  mockApi({
    'GET /api/games/g1': () =>
      gameView({ rounds: [{ ...rounds[0]!, challenges: [tower] }], clock: playing }),
  })
  renderApp(<App />, '/g/g1/c/c7')
  expect(await screen.findByText('Number answers are coming soon.')).toBeInTheDocument()
  expect(screen.getByLabelText('Your answer')).toBeDisabled()
})

describe('hints', () => {
  const hinted = quiz('h1', { hint_cost: 2 })
  const view = (clock: Record<string, unknown> = playing) =>
    gameView({ rounds: [{ ...rounds[0]!, challenges: [hinted] }], teams: teams3, clock })
  const taken = {
    challenge_id: 'h1',
    hint: 'You can sit on it!',
    cost: 2,
    player_name: 'Bo',
    created_at: '2026-01-01T12:02:00Z',
  }

  it('asks twice, then shows the hint', async () => {
    setSession(session)
    let asked = false
    const calls = mockApi({
      'GET /api/games/g1': () => view(),
      'GET /api/me/submissions': () => [],
      'GET /api/me/hints': () => (asked ? [taken] : []),
      'POST /api/hints': () => {
        asked = true
        return jsonResponse(taken, { status: 201 })
      },
    })
    renderApp(<App />, '/g/g1/c/h1')
    await userEvent.click(
      await screen.findByRole('button', { name: 'Get a hint (costs 2 pts)' }),
    )
    expect(screen.getByText(/Your team loses 2 pts whatever happens/)).toBeInTheDocument()
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
    await userEvent.click(
      screen.getByRole('button', { name: 'Yes, show the hint (−2 pts)' }),
    )
    expect(await screen.findByText('You can sit on it!')).toBeInTheDocument()
    expect(screen.getByText('Hint (−2 pts, asked by Bo)')).toBeInTheDocument()
    expect(calls.find((c) => c.method === 'POST')!.body).toEqual({ challenge_id: 'h1' })
  })

  it('shows an error, and no button once the round is over', async () => {
    setSession(session)
    mockApi({
      'GET /api/games/g1': () => view(),
      'GET /api/me/submissions': () => [],
      'GET /api/me/hints': () => [],
      'POST /api/hints': () =>
        jsonResponse({ detail: "This challenge isn't open." }, { status: 409 }),
    })
    renderApp(<App />, '/g/g1/c/h1')
    const button = await screen.findByRole('button', { name: /Get a hint/ })
    await userEvent.click(button)
    await userEvent.click(screen.getByRole('button', { name: /Yes, show the hint/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      "This challenge isn't open.",
    )
  })

  it('keeps a taken hint visible after the round, with 1 pt wording', async () => {
    setSession(session)
    mockApi({
      'GET /api/games/g1': () => view({ phase: 'finished', next_round_id: null }),
      'GET /api/me/submissions': () => [],
      'GET /api/me/hints': () => [{ ...taken, cost: 1 }],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText('Hint (−1 pt, asked by Bo)')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Get a hint/ })).toBeNull()
  })
})

it('shows a text stub for a non-quiz text challenge', async () => {
  const text = { id: 'c6', type: 'best_by_deadline', kind: 'text', prompt: 'Name it' }
  mockApi({
    'GET /api/games/g1': () =>
      gameView({
        rounds: [{ ...rounds[0]!, challenges: [text] }],
        clock: playing,
      }),
  })
  renderApp(<App />, '/g/g1/c/c6')
  expect(await screen.findByText('Text answers are coming soon.')).toBeInTheDocument()
})

it('shows checking and host-check states without any reason', async () => {
  setSession(session)
  let result = 'checking'
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => [sub('q1', result, 0, 'Aisle 7')],
    'GET /api/games/g1/leaderboard': () => ({
      teams: [],
      challenges: [
        {
          challenge_id: 'q1',
          answers: [{ team_id: 't2', result: 'checking', points: 0 }],
        },
      ],
    }),
  })
  const { unmount } = renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText('Checking…')).toBeInTheDocument()
  expect(screen.getByText('Answered')).toBeInTheDocument()
  expect(screen.queryByText(/✓|✗/)).not.toBeInTheDocument()
  unmount()
  result = 'review'
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText('Host check')).toBeInTheDocument()
})

it('item challenges ask for the item number from the price tag', async () => {
  setSession(session)
  const item = { id: 'i1', type: 'item', kind: 'text', prompt: 'A soft toy under £5' }
  const calls = mockApi({
    'GET /api/games/g1': () =>
      gameView({ rounds: [{ ...rounds[0]!, challenges: [item] }], clock: playing }),
    'GET /api/me/submissions': () => [],
    'POST /api/submissions': () =>
      jsonResponse(sub('i1', 'pending', 0, '002.638.50'), { status: 201 }),
  })
  renderApp(<App />, '/g/g1/c/i1')
  const input = await screen.findByLabelText('Your item number')
  expect(input).toHaveAttribute('inputmode', 'decimal')
  expect(input).toHaveAttribute('placeholder', '002.638.50')
  expect(screen.getByText('On the price tag')).toBeInTheDocument()
  await userEvent.type(input, '002.638.50')
  await userEvent.click(screen.getByRole('button', { name: 'Save answer' }))
  const post = calls.find((c) => c.method === 'POST')
  expect(post?.body).toEqual({
    challenge_id: 'i1',
    answer: '002.638.50',
    request_id: expect.any(String) as unknown,
  })
})

describe('price hunts', () => {
  const hunt = {
    id: 'h1',
    type: 'price_hunt',
    kind: 'photo',
    prompt: 'Cheapest tag you can find',
    rank: 'lowest',
  }
  const huntGame = () =>
    gameView({
      rounds: [{ ...rounds[0]!, double_points: false, challenges: [hunt] }],
      clock: playing,
    })
  const huntSub = (result: string, points: number, found: string | null) => ({
    ...sub('h1', result, points),
    answer: null,
    photo_url: '/photos/tag.jpg',
    photo_urls: ['/photos/tag.jpg'],
    found,
  })

  beforeEach(() => {
    setSession(session)
    stubXHR()
  })

  it('shows what was found and invites a better tag', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [
        {
          ...huntSub('correct', 3, 'HÖKGÖK Scented candle in glass · £0.50'),
          can_change: true,
        },
      ],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(
      await screen.findByText('HÖKGÖK Scented candle in glass · £0.50'),
    ).toBeInTheDocument()
    expect(screen.getByText('up to 50 pts')).toBeInTheDocument()
    expect(screen.getByText('✓ Valid +3')).toBeInTheDocument()
    expect(screen.getByText('Changeable', { selector: 'span' })).toBeInTheDocument()
    // A better tag replaces it: behind a button, with a way back.
    await userEvent.click(screen.getByRole('button', { name: 'Change answer' }))
    expect(screen.getByText('New photo')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Keep current photo' }))
    expect(screen.getByRole('button', { name: 'Change answer' })).toBeInTheDocument()
  })

  it('asks for a retake when the tag could not be read', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [
        { ...huntSub('retake', 0, null), can_change: true },
      ],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText('Retake')).toBeInTheDocument()
    expect(screen.getByText('Get closer. No glare.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled()
  })

  it('waits while the tag is being read', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [huntSub('checking', 0, null)],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText('Checking…')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Take photo' })).toBeNull()
  })

  it('a tag that is not valid can be replaced straight away', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [
        { ...huntSub('incorrect', 0, null), can_change: true, attempts: 3 },
      ],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText('✗ Not valid')).toBeInTheDocument()
    expect(screen.getByText('Changed 2×')).toBeInTheDocument()
    expect(screen.getByText('New photo')).toBeInTheDocument()
  })
})

it('a resend of the same answer carries the same request id; a new answer a new one', async () => {
  setSession(session)
  let tries = 0
  const calls = mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => [],
    'POST /api/submissions': () => {
      tries += 1
      return jsonResponse({ detail: 'Something broke.' }, { status: 500 })
    },
  })
  renderApp(<App />, '/g/g1/c/q1')
  const input = await screen.findByLabelText('Your answer')
  await userEvent.type(input, 'Aisle 7')
  const button = screen.getByRole('button', { name: 'Save answer' })
  await userEvent.click(button)
  await screen.findByText('Something broke.')
  await userEvent.click(button)
  await waitFor(() => expect(tries).toBe(2))
  await userEvent.type(input, '!')
  await userEvent.click(button)
  await waitFor(() => expect(tries).toBe(3))
  const ids = calls
    .filter((c) => c.method === 'POST')
    .map((c) => (c.body as { request_id: string }).request_id)
  expect(ids[0]).toBe(ids[1])
  expect(ids[2]).not.toBe(ids[0])
})

it('says "First!" when your team wins a race, and who else did', async () => {
  setSession(session)
  let result = 'checking'
  let answers: object[] = [{ team_id: 't2', result: 'correct', points: 30, first: true }]
  mockApi({
    'GET /api/games/g1': () => game(),
    'GET /api/me/submissions': () => [
      {
        ...sub('c5', result, result === 'correct' ? 30 : 0),
        answer: null,
        photo_url: '/photos/abc.jpg',
        photo_urls: ['/photos/abc.jpg'],
      },
    ],
    'GET /api/games/g1/leaderboard': () => ({
      teams: [],
      challenges: [{ challenge_id: 'c5', answers }],
    }),
  })
  const { queryClient } = renderApp(<App />, '/g/g1/c/c5')
  const others = await screen.findByRole('region', { name: 'Other teams' })
  expect(within(others).getByText('✓ first')).toBeInTheDocument()
  expect(screen.queryByText('First!')).not.toBeInTheDocument()

  // Blue's find is overruled; ours lands and is now the first.
  result = 'correct'
  answers = [
    { team_id: 't1', result: 'correct', points: 30, first: true },
    { team_id: 't2', result: 'incorrect', points: 0, first: false },
  ]
  await act(() => queryClient.invalidateQueries())
  expect(await screen.findByTestId('verdict-stamp')).toHaveTextContent('First!')
  expect(screen.getAllByText('First!')).toHaveLength(2) // the stamp and the badge
  expect(within(others).getByText('✗ wrong')).toBeInTheDocument()
})
