import { toast } from '@/components/ui/toast'

/** The link that joins a game: its code, ready to type a name. */
export const joinUrl = (code: string) => `${window.location.origin}/join/${code}`

export async function copyLink(url: string, what: string) {
  try {
    await navigator.clipboard.writeText(url)
    toast.add({ title: `${what} copied` })
  } catch {
    toast.add({ title: 'Could not copy', description: url, type: 'error' })
  }
}
