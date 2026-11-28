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
export type TeamAnswer = Schemas['TeamAnswer']
export type JudgedAnswer = Schemas['JudgedAnswer']
export type ReviewDecision = Schemas['ReviewBody']['decision']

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

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'

async function request<T>(
  method: Method,
  url: string,
  { body, headers }: { body?: unknown; headers?: Record<string, string> } = {},
): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: {
      Accept: 'application/json',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    let detail: string | undefined
    try {
      const data = (await res.json()) as { detail?: unknown }
      if (typeof data.detail === 'string') detail = data.detail
    } catch {
      // Not JSON; fall back to the status line.
    }
    throw new ApiError(res.status, res.statusText, url, detail)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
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
export const del = (url: string, headers?: Record<string, string>) =>
  request<undefined>('DELETE', url, { headers })

const player = (token: string) => ({ Authorization: `Bearer ${token}` })
const admin = (token: string) => ({ 'X-Admin-Token': token })
const g = (gameId: string) => `/api/games/${encodeURIComponent(gameId)}`

export const fetchHealth = () => getJSON<Health>('/api/health')
export const createGame = (title: string | null) =>
  postJSON<CreatedGame>('/api/games', { title })
export const fetchGame = (gameId: string) => getJSON<GameView>(g(gameId))
export const fetchJoinInfo = (code: string) =>
  getJSON<JoinInfo>(`/api/join/${encodeURIComponent(code)}`)
export const joinGame = (code: string, name: string) =>
  postJSON<Session>(`/api/join/${encodeURIComponent(code)}`, { name })
export const fetchMe = (token: string) => getJSON<Me>('/api/me', player(token))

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
export const rotateInvite = (gameId: string, token: string, teamId: string) =>
  postJSON<AdminTeam>(
    `${g(gameId)}/teams/${teamId}/rotate-invite`,
    undefined,
    admin(token),
  )
export const kickPlayer = (gameId: string, token: string, playerId: string) =>
  del(`${g(gameId)}/players/${playerId}`, admin(token))
export const startNextRound = (gameId: string, token: string) =>
  postJSON<Clock>(`${g(gameId)}/rounds/next`, undefined, admin(token))
export const endRound = (gameId: string, token: string) =>
  postJSON<Clock>(`${g(gameId)}/rounds/end`, undefined, admin(token))
export const extendRound = (gameId: string, token: string, minutes: number) =>
  postJSON<Clock>(`${g(gameId)}/rounds/extend`, { minutes }, admin(token))

export const submitAnswer = (token: string, challengeId: string, answer: string) =>
  postJSON<MySubmission>(
    '/api/submissions',
    { challenge_id: challengeId, answer },
    player(token),
  )
export const fetchMySubmissions = (token: string) =>
  getJSON<MySubmission[]>('/api/me/submissions', player(token))
export const fetchLeaderboard = (gameId: string) =>
  getJSON<Leaderboard>(`${g(gameId)}/leaderboard`)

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
