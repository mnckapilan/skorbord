import { ApiError } from '@/lib/api'

/** The invite code from what was typed or pasted: a bare code, or a whole join link. */
export function inviteCode(text: string): string {
  const trimmed = text.trim()
  const fromLink = /\/join\/([^/?#\s]+)/.exec(trimmed)
  return fromLink ? decodeURIComponent(fromLink[1]!) : trimmed
}

/** What to tell a player whose code or join link didn't lead to a team. */
export function joinErrorMessage(error: Error): string {
  if (isNotFound(error)) {
    return "We can't find a team with that code. Check it with your host: capitals and symbols count."
  }
  return error.message
}

export const isNotFound = (error: Error) =>
  error instanceof ApiError && error.status === 404
