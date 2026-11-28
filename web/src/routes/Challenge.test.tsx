import { act, fireEvent, screen, within } from '@testing-library/react'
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

const session = { token: 'ptok', gameId: 'g1', playerId: 'p1', teamId: 't1' }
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
      { id: 'c4', type: 'guess', kind: 'number', prompt: 'Guess the price' },
      { id: 'c5', type: 'first_correct', kind: 'photo', prompt: 'Snap a hat' },
    ],
  },
  { id: 'r2', title: 'Finale', minutes: 20, double_points: false, challenges: [] },
]
const teams3 = [
  { id: 't1', name: 'Red', color: '#f00', players: [] },
  { id: 't2', name: 'Blue', color: '#00f', players: [] },
  { id: 't3', name: 'Green', color: '#0f0', players: [] },
  { id: 't4', name: 'Pink', color: '#f0f', players: [] },
]
const sub = (challenge_id: string, result: string, points: number, answer = 'x') => ({
  id: `s-${challenge_id}`,
  challenge_id,
  answer,
  photo_url: null,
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
  const button = await screen.findByRole('button', { name: 'Submit answer' })
  expect(button).toBeDisabled()
  expect(screen.getByText('Your team gets one answer.')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Your answer'), '  Aisle 7 ')
  await userEvent.click(button)
  expect(await screen.findByText("Your team's answer")).toBeInTheDocument()
  expect(screen.getByText('Aisle 7')).toBeInTheDocument()
  expect(screen.getByText(/Answered by Bo: ✓ \+2/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Submit answer' })).not.toBeInTheDocument()
  const post = calls.find((c) => c.method === 'POST')!
  expect(post.body).toEqual({ challenge_id: 'q1', answer: 'Aisle 7' })
  expect(post.headers.get('Authorization')).toBe('Bearer ptok')
  expect(await screen.findByText('Answer locked in')).toBeInTheDocument()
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
  await userEvent.click(screen.getByRole('button', { name: 'Submit answer' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Your team already answered this.',
  )
  expect(await screen.findByText('Nope')).toBeInTheDocument()
  expect(screen.getByText(/Answered by Bo: ✗/)).toBeInTheDocument()
})

it('is read-only for non-players', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText(/join link/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Submit answer' })).not.toBeInTheDocument()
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
    expect(screen.getByText("Your team's photo")).toBeInTheDocument()
    expect(screen.getByText(/✓ \+2/, { selector: 'p' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Send photo|Take photo/ })).toBeNull()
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
      'The upload failed. Check your connection and try again.',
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
      'GET /api/me/submissions': () => [photoSub('incorrect', 0)],
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByText(/✗ that one didn't count/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: "Your team's answer" })).toBeInTheDocument()
    expect(screen.getByText('Try another photo:')).toBeInTheDocument()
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
    expect(await screen.findByText(/The host will check this one\./)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: "Your team's answer" })).toBeInTheDocument()
  })

  it('says the photo is being checked', async () => {
    mockApi({
      'GET /api/games/g1': () => game(),
      'GET /api/me/submissions': () => [photoSub('checking', 0)],
    })
    renderApp(<App />, '/g/g1/c/c5')
    expect(await screen.findByText(/Checking your photo…/)).toBeInTheDocument()
  })
})

it('shows a disabled number stub', async () => {
  mockApi({ 'GET /api/games/g1': () => game() })
  renderApp(<App />, '/g/g1/c/c4')
  expect(await screen.findByText('Number answers are coming soon.')).toBeInTheDocument()
  expect(screen.getByLabelText('Your answer')).toBeDisabled()
  expect(screen.getByLabelText('Your answer')).toHaveAttribute('inputmode', 'decimal')
  expect(screen.getByRole('button', { name: 'Submit answer' })).toBeDisabled()
})

it('shows a text stub for a non-quiz text challenge', async () => {
  const text = { id: 'c6', type: 'guess', kind: 'text', prompt: 'Name it' }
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
  expect(await screen.findByText(/Checking your answer…/)).toBeInTheDocument()
  expect(screen.getByText('Checking…')).toBeInTheDocument()
  expect(screen.getByText('Answered')).toBeInTheDocument()
  expect(screen.queryByText(/✓|✗/)).not.toBeInTheDocument()
  unmount()
  result = 'review'
  renderApp(<App />, '/g/g1/c/q1')
  expect(await screen.findByText(/The host will check this one\./)).toBeInTheDocument()
  expect(screen.getByText('Host check')).toBeInTheDocument()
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
  const input = await screen.findByLabelText('Item number')
  expect(input).toHaveAttribute('inputmode', 'decimal')
  expect(input).toHaveAttribute('placeholder', '002.638.50')
  expect(
    screen.getByText("It's on the price tag. Your team gets one answer."),
  ).toBeInTheDocument()
  await userEvent.type(input, '002.638.50')
  await userEvent.click(screen.getByRole('button', { name: 'Submit answer' }))
  const post = calls.find((c) => c.method === 'POST')
  expect(post?.body).toEqual({ challenge_id: 'i1', answer: '002.638.50' })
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
        huntSub('correct', 3, 'HÖKGÖK Scented candle in glass · £0.50'),
      ],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(
      await screen.findByText('HÖKGÖK Scented candle in glass · £0.50'),
    ).toBeInTheDocument()
    expect(screen.getByText('up to 5 pts')).toBeInTheDocument()
    expect(screen.getByText(/Answered by Bo: ✓ \+3/)).toBeInTheDocument()
    expect(screen.getByText('Found a better one? Send its tag:')).toBeInTheDocument()
    expect(
      screen.getByText(/The best tag across all teams scores the most/),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled()
  })

  it('asks for a retake when the tag could not be read', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [huntSub('retake', 0, null)],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(
      await screen.findByText(/We couldn't read it\. Take it again so it's sharp/),
    ).toBeInTheDocument()
    expect(screen.getByText(/Retake the tag: get close, avoid glare/)).toBeInTheDocument()
    expect(screen.getByText('Retake')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeEnabled()
  })

  it('waits while the tag is being read', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [huntSub('checking', 0, null)],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText(/Checking your photo/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Take photo' })).toBeNull()
  })

  it('a tag that did not count can be replaced without "didn\'t count" wording', async () => {
    mockApi({
      'GET /api/games/g1': huntGame,
      'GET /api/me/submissions': () => [huntSub('incorrect', 0, null)],
    })
    renderApp(<App />, '/g/g1/c/h1')
    expect(await screen.findByText(/✗ not quite/)).toBeInTheDocument()
    expect(screen.getByText('Found a better one? Send its tag:')).toBeInTheDocument()
  })
})
