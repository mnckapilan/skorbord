const SESSION_KEY = 'skorbord.session'
const ADMIN_KEY = 'skorbord.admin'

export type StoredSession = {
  token: string
  gameId: string
  playerId: string
  teamId: string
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
  return s?.token && s.gameId && s.playerId && s.teamId ? (s as StoredSession) : null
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

export function getAdminToken(gameId: string): string | null {
  return adminTokens()[gameId] ?? null
}

export function setAdminToken(gameId: string, token: string) {
  localStorage.setItem(ADMIN_KEY, JSON.stringify({ ...adminTokens(), [gameId]: token }))
}

export function adminGameIds(): string[] {
  return Object.keys(adminTokens())
}
