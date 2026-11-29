import type { components } from './api-types'

type Schemas = components['schemas']
export type Clock = Schemas['Clock']
export type GameView = Schemas['GameView']
export type TeamView = Schemas['TeamView']
export type PublicRound = Schemas['PublicRound']
export type JoinInfo = Schemas['JoinInfo']
export type Session = Schemas['Session']
export type Me = Schemas['Me']
export type AdminView = Schemas['AdminView']
export type AdminTeam = Schemas['AdminTeam']
export type PlayerView = Schemas['PlayerView']
export type CreatedGame = Schemas['CreatedGame']
export type Health = Schemas['Health']
export type PublicChallenge = Schemas['PublicChallenge']
export type MySubmission = Schemas['MySubmission']
export type TeamScore = Schemas['TeamScore']
export type Leaderboard = Schemas['Leaderboard']
export type Feed = Schemas['Feed']
export type FeedEvent = Schemas['FeedEvent']
export type TeamAnswer = Schemas['TeamAnswer']
export type CatalogueStatus = Schemas['CatalogueStatus']
export type CatalogueItem = Schemas['CatalogueItem']
export type CatalogueLocation = Schemas['CatalogueLocation']
export type JudgedAnswer = Schemas['JudgedAnswer']
export type ReviewDecision = Schemas['ReviewBody']['decision']
export type Gallery = Schemas['Gallery']
export type GalleryPhoto = Schemas['GalleryPhoto']
export type TakenHint = Schemas['TakenHint']
export type Recap = Schemas['Recap']
export type RecapRound = Schemas['RecapRound']
export type RecapChallenge = Schemas['RecapChallenge']
export type RecapEntry = Schemas['RecapEntry']
export type Adjustment = Schemas['Adjustment']

export class ApiError extends Error {
  readonly status: number
  /** The server's human readable `detail`, when it sent one. */
  readonly detail: string | undefined
  constructor(status: number, statusText: string, url: string, detail?: string) {
    super(detail ?? `${status} ${statusText} (${url})`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

/** The server doesn't know it (404), or no longer knows you (401): a deleted game, say. */
export const isGone = (error: Error | null) =>
  error instanceof ApiError && (error.status === 404 || error.status === 401)

/**
 * The server never answered: no connection, or one too slow to be useful. Store Wi-Fi does
 * this a lot, often while the phone still thinks it's online.
 */
export class NetworkError extends Error {
  readonly reason: 'offline' | 'timeout'
  constructor(reason: 'offline' | 'timeout') {
    super(
      reason === 'timeout'
        ? 'The connection is too slow right now. Try again in a moment.'
        : 'No connection. Check your Wi-Fi or mobile data and try again.',
    )
    this.name = 'NetworkError'
    this.reason = reason
  }
}

export const NET = {
  /** Give up on a request with no response by then; a dead Wi-Fi link can hang for minutes. */
  requestTimeoutMs: 15_000,
  /** Give up on an upload that makes no progress (or gets no response) for this long. */
  uploadStallMs: 30_000,
}

/**
 * What to tell a player whose send failed. A request can reach the server even when its
 * response never arrives, so after a network failure we can't say it didn't send: refetching
 * shows what the server has, and sending again is safe (a resend carries the same request id,
 * so the server returns what it stored instead of a duplicate).
 */
export function sendError(error: Error, what: string): string {
  if (!(error instanceof NetworkError)) return error.message
  const why = error.reason === 'timeout' ? 'The connection is too slow' : 'No connection'
  return `${why}, so we can't tell whether your ${what} got through. Not showing up? Send again.`
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/** The server's `detail` from an error body, if it sent one. */
function detailOf(data: unknown): string | undefined {
  if (typeof data === 'object' && data !== null && 'detail' in data) {
    const { detail } = data
    if (typeof detail === 'string') return detail
  }
  return undefined
}

async function request<T>(
  method: Method,
  url: string,
  { body, headers }: { body?: unknown; headers?: Record<string, string> } = {},
): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), NET.requestTimeoutMs)
  try {
    const res = await fetch(url, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })
    if (!res.ok) {
      let detail: string | undefined
      try {
        detail = detailOf(await res.json())
      } catch {
        // Not JSON; fall back to the status line.
      }
      throw new ApiError(res.status, res.statusText, url, detail)
    }
    if (res.status === 204) return undefined as T
    return (await res.json()) as T
  } catch (err) {
    // fetch rejects with a TypeError when the network fails, mid-body included.
    if (controller.signal.aborted) throw new NetworkError('timeout')
    if (err instanceof TypeError) throw new NetworkError('offline')
    throw err
  } finally {
    clearTimeout(timer)
  }
}

export const getJSON = <T>(url: string, headers?: Record<string, string>) =>
  request<T>('GET', url, { headers })
export const postJSON = <T>(
  url: string,
  body?: unknown,
  headers?: Record<string, string>,
) => request<T>('POST', url, { body, headers })
export const patchJSON = <T>(
  url: string,
  body: unknown,
  headers?: Record<string, string>,
) => request<T>('PATCH', url, { body, headers })
export const putJSON = <T>(
  url: string,
  body: unknown,
  headers?: Record<string, string>,
) => request<T>('PUT', url, { body, headers })
export const del = (url: string, headers?: Record<string, string>) =>
  request<undefined>('DELETE', url, { headers })

const player = (token: string) => ({ Authorization: `Bearer ${token}` })
const admin = (token: string) => ({ 'X-Admin-Token': token })
const g = (gameId: string) => `/api/games/${encodeURIComponent(gameId)}`

export const fetchHealth = () => getJSON<Health>('/api/health')
export const createGame = (title: string) =>
  postJSON<CreatedGame>('/api/games', { title })
export const fetchGame = (gameId: string) => getJSON<GameView>(g(gameId))
export const fetchJoinInfo = (code: string) =>
  getJSON<JoinInfo>(`/api/join/${encodeURIComponent(code)}`)
export const joinGame = (code: string, name: string, requestId?: string) =>
  postJSON<Session>(`/api/join/${encodeURIComponent(code)}`, {
    name,
    request_id: requestId,
  })
export const fetchMe = (token: string) => getJSON<Me>('/api/me', player(token))
/** Join a team, or switch to it. */
export const pickTeam = (token: string, teamId: string) =>
  putJSON<Me>('/api/me/team', { team_id: teamId }, player(token))
/** Start a team and join it. */
export const startTeam = (token: string, name: string) =>
  postJSON<Me>('/api/me/team', { name }, player(token))

export const fetchAdmin = (gameId: string, token: string) =>
  getJSON<AdminView>(`${g(gameId)}/admin`, admin(token))
export const addTeam = (gameId: string, token: string, name: string) =>
  postJSON<AdminTeam>(`${g(gameId)}/teams`, { name }, admin(token))
export const updateTeam = (
  gameId: string,
  token: string,
  teamId: string,
  body: { name?: string; color?: string },
) => patchJSON<AdminTeam>(`${g(gameId)}/teams/${teamId}`, body, admin(token))
export const deleteTeam = (gameId: string, token: string, teamId: string) =>
  del(`${g(gameId)}/teams/${teamId}`, admin(token))
export const movePlayer = (
  gameId: string,
  token: string,
  playerId: string,
  teamId: string,
) =>
  putJSON<AdminView>(
    `${g(gameId)}/players/${playerId}/team`,
    { team_id: teamId },
    admin(token),
  )
export const kickPlayer = (gameId: string, token: string, playerId: string) =>
  del(`${g(gameId)}/players/${playerId}`, admin(token))
export const deleteGame = (gameId: string, token: string) => del(g(gameId), admin(token))
export const startNextRound = (gameId: string, token: string) =>
  postJSON<Clock>(`${g(gameId)}/rounds/next`, undefined, admin(token))
export const endRound = (gameId: string, token: string) =>
  postJSON<Clock>(`${g(gameId)}/rounds/end`, undefined, admin(token))
export const extendRound = (gameId: string, token: string, minutes: number) =>
  postJSON<Clock>(`${g(gameId)}/rounds/extend`, { minutes }, admin(token))

export const submitAnswer = (
  token: string,
  challengeId: string,
  answer: string,
  requestId?: string,
) =>
  postJSON<MySubmission>(
    '/api/submissions',
    { challenge_id: challengeId, answer, request_id: requestId },
    player(token),
  )
export const fetchMySubmissions = (token: string) =>
  getJSON<MySubmission[]>('/api/me/submissions', player(token))
export const fetchMyHints = (token: string) =>
  getJSON<TakenHint[]>('/api/me/hints', player(token))
export const takeHint = (token: string, challengeId: string) =>
  postJSON<TakenHint>('/api/hints', { challenge_id: challengeId }, player(token))
export const fetchLeaderboard = (gameId: string) =>
  getJSON<Leaderboard>(`${g(gameId)}/leaderboard`)

export const fetchFeed = (gameId: string) => getJSON<Feed>(`${g(gameId)}/feed`)

export const fetchCatalogueStatus = (gameId: string, token: string) =>
  getJSON<CatalogueStatus>(`${g(gameId)}/catalogue`, admin(token))
export const searchCatalogue = (gameId: string, token: string, q: string) =>
  getJSON<CatalogueItem[]>(
    `${g(gameId)}/catalogue/items?q=${encodeURIComponent(q)}`,
    admin(token),
  )

export const fetchJudging = (gameId: string, token: string) =>
  getJSON<JudgedAnswer[]>(`${g(gameId)}/judging`, admin(token))
export const reviewSubmission = (
  gameId: string,
  token: string,
  submissionId: string,
  decision: ReviewDecision,
) =>
  postJSON<JudgedAnswer>(
    `${g(gameId)}/submissions/${encodeURIComponent(submissionId)}/review`,
    { decision },
    admin(token),
  )

export const fetchGallery = (gameId: string) => getJSON<Gallery>(`${g(gameId)}/gallery`)
export const fetchRecap = (gameId: string) => getJSON<Recap>(`${g(gameId)}/recap`)

export const fetchAdjustments = (gameId: string, token: string) =>
  getJSON<Adjustment[]>(`${g(gameId)}/adjustments`, admin(token))
export const addAdjustment = (
  gameId: string,
  token: string,
  body: { team_id: string; points: number; reason: string },
) => postJSON<Adjustment>(`${g(gameId)}/adjustments`, body, admin(token))
export const deleteAdjustment = (gameId: string, token: string, adjustmentId: string) =>
  del(`${g(gameId)}/adjustments/${encodeURIComponent(adjustmentId)}`, admin(token))

/**
 * Upload a photo answer: one photo per photo the challenge asks for, in order. Uses
 * XMLHttpRequest because fetch can't report upload progress; `onProgress` gets 0..1. Fails
 * with an ApiError (server said no) or a NetworkError (no connection, or no progress and no
 * response for `NET.uploadStallMs`: a slow upload is fine, a stuck one is not).
 */
export function uploadPhoto(
  token: string,
  challengeId: string,
  photos: Blob[],
  onProgress: (fraction: number) => void = () => {},
  requestId?: string,
): Promise<MySubmission> {
  const url = '/api/submissions/photo'
  const form = new FormData()
  form.append('challenge_id', challengeId)
  if (requestId) form.append('request_id', requestId)
  photos.forEach((photo, i) => form.append('photo', photo, `photo-${i + 1}.jpg`))
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    let stall: ReturnType<typeof setTimeout> | undefined
    const arm = () => {
      clearTimeout(stall)
      stall = setTimeout(() => {
        xhr.abort()
        reject(new NetworkError('timeout'))
      }, NET.uploadStallMs)
    }
    xhr.open('POST', url)
    xhr.setRequestHeader('Accept', 'application/json')
    xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    xhr.upload.onprogress = (e) => {
      arm()
      if (e.lengthComputable) onProgress(e.loaded / e.total)
    }
    xhr.upload.onload = arm // sent; now the response gets the same grace
    xhr.onload = () => {
      clearTimeout(stall)
      let data: unknown
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        data = undefined
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as MySubmission)
      else reject(new ApiError(xhr.status, xhr.statusText, url, detailOf(data)))
    }
    xhr.onerror = () => {
      clearTimeout(stall)
      reject(new NetworkError('offline'))
    }
    arm()
    xhr.send(form)
  })
}
