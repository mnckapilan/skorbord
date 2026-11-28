const SESSION_KEY = 'skorbord.session'
const ADMIN_KEY = 'skorbord.admin'

/** Who you are on this phone. Your team isn't stored: you can switch, so it comes from the
 * live game view (`useMyTeam`). */
export type StoredSession = {
  token: string
  gameId: string
  playerId: string
}

function read<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key)
    return raw === null ? null : (JSON.parse(raw) as T)
  } catch {
    return null
  }
}

export function getSession(): StoredSession | null {
  const s = read<Partial<StoredSession>>(SESSION_KEY)
  return s?.token && s.gameId && s.playerId
    ? { token: s.token, gameId: s.gameId, playerId: s.playerId }
    : null
}

export function setSession(session: StoredSession) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session))
}

export function clearSession() {
  localStorage.removeItem(SESSION_KEY)
}

function adminTokens(): Record<string, string> {
  const t = read<unknown>(ADMIN_KEY)
  return t && typeof t === 'object' && !Array.isArray(t)
    ? (t as Record<string, string>)
    : {}
}

/** Server tokens are URL-safe base64; anything else (e.g. a mangled link) can't be valid. */
export const isTokenShaped = (token: string) => /^[A-Za-z0-9_-]{1,128}$/.test(token)

export function getAdminToken(gameId: string): string | null {
  const token = adminTokens()[gameId]
  return token && isTokenShaped(token) ? token : null
}

export function forgetAdminToken(gameId: string) {
  const rest = Object.fromEntries(
    Object.entries(adminTokens()).filter(([id]) => id !== gameId),
  )
  localStorage.setItem(ADMIN_KEY, JSON.stringify(rest))
}

export function setAdminToken(gameId: string, token: string) {
  localStorage.setItem(ADMIN_KEY, JSON.stringify({ ...adminTokens(), [gameId]: token }))
}

export function adminGameIds(): string[] {
  return Object.keys(adminTokens())
}
