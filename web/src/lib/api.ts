import type { components } from './api-types'

export type Game = components['schemas']['PublicGame']
export type Round = components['schemas']['PublicRound']
export type Team = components['schemas']['PublicTeam']
export type Challenge = components['schemas']['PublicChallenge']
export type Health = components['schemas']['Health']

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, statusText: string, url: string) {
    super(`${status} ${statusText} (${url})`)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function getJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { Accept: 'application/json', ...init?.headers },
  })
  if (!res.ok) throw new ApiError(res.status, res.statusText, url)
  return (await res.json()) as T
}

export const fetchGame = () => getJSON<Game>('/api/game')
export const fetchHealth = () => getJSON<Health>('/api/health')
