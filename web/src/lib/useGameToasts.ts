import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { toast } from '@/components/ui/toast'
import { BURST, describe, freshEvents, soleLeader } from './feed'
import { feedQuery, gameQuery, leaderboardQuery } from './queries'

const TIMEOUT_MS = 4000

/**
 * Toasts what just happened in the game: scores, race places, hunt leads, host points (the
 * server's feed, so nothing the board hides) and lead changes. Only news: whatever was there
 * when the screen first loaded is never toasted, and a burst (a phone back from the
 * background) becomes one summary. Mount once per game.
 */
export function useGameToasts(gameId: string, myTeamId: string | null) {
  const game = useQuery(gameQuery(gameId))
  const feed = useQuery(feedQuery(gameId))
  const board = useQuery(leaderboardQuery(gameId))
  const seen = useRef<{ gameId: string; ids: Set<string> } | null>(null)
  const leader = useRef<{ gameId: string; teamId: string | null } | null>(null)

  useEffect(() => {
    if (!feed.data || !game.data) return
    const ids = feed.data.events.map((e) => e.id)
    if (seen.current?.gameId !== gameId) {
      seen.current = { gameId, ids: new Set(ids) }
      return
    }
    const fresh = freshEvents(feed.data.events, seen.current.ids)
    ids.forEach((id) => seen.current!.ids.add(id))
    if (fresh.length > BURST) {
      toast.add({
        title: `${fresh.length} new updates`,
        description: 'See the Board for the latest.',
        type: 'info',
        timeout: TIMEOUT_MS,
        priority: 'low',
      })
      return
    }
    for (const event of fresh) {
      const line = describe(event, game.data, myTeamId)
      toast.add({
        title: line.title,
        description: line.detail,
        type: line.mine ? 'success' : 'info',
        timeout: TIMEOUT_MS,
        priority: 'low',
      })
    }
  }, [feed.data, game.data, gameId, myTeamId])

  useEffect(() => {
    if (!board.data || !game.data) return
    const now = soleLeader(board.data)
    const before = leader.current
    leader.current = { gameId, teamId: now }
    if (before?.gameId !== gameId || now === null || now === before.teamId) return
    const team = game.data.teams.find((t) => t.id === now)
    toast.add({
      title:
        now === myTeamId
          ? 'You take the lead!'
          : `${team?.name ?? 'A team'} takes the lead`,
      type: now === myTeamId ? 'success' : 'info',
      timeout: TIMEOUT_MS,
      priority: 'low',
    })
  }, [board.data, game.data, gameId, myTeamId])
}
