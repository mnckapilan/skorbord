import { matchPath } from 'react-router-dom'
import type { GameView } from '@/lib/api'

export type Back = { to: string; label: string }

/** Where "back" goes from this screen: rounds and the results go to Play, the gallery to the results, a challenge to its round. */
export function backFor(pathname: string, game: GameView | undefined): Back | null {
  const base = (id: string) => `/g/${id}`
  const round = matchPath('/g/:gameId/r/:roundId', pathname)
  if (round) return { to: base(round.params.gameId!), label: 'Rounds' }
  if (matchPath('/g/:gameId/gallery', pathname)) {
    return { to: `${base(pathname.split('/')[2]!)}/results`, label: 'Results' }
  }
  if (matchPath('/g/:gameId/results', pathname)) {
    return { to: base(pathname.split('/')[2]!), label: 'Play' }
  }
  const challenge = matchPath('/g/:gameId/c/:challengeId', pathname)
  if (challenge) {
    const gameId = challenge.params.gameId!
    const r = game?.rounds.find((r) =>
      r.challenges.some((c) => c.id === challenge.params.challengeId),
    )
    return r ? { to: `${base(gameId)}/r/${r.id}`, label: r.title } : null
  }
  return null
}
