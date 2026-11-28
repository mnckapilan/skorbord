/** The invite code from what was typed or pasted: a bare code, or a whole join link. */
export function inviteCode(text: string): string {
  const trimmed = text.trim()
  const fromLink = /\/join\/([^/?#\s]+)/.exec(trimmed)
  return fromLink ? decodeURIComponent(fromLink[1]!) : trimmed
}
