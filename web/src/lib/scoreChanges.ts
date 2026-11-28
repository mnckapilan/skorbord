import { useEffect, useState } from 'react'
import type { TeamScore } from '@/lib/api'

export type ScoreChange = { key: number; points: number; ranks: number }

const SHOW_MS = 4000

/**
 * What changed for each team since this screen last saw the board: points gained or lost and
 * places moved (positive = up). Changes show for a few seconds after the latest one; the first
 * board seen isn't a change.
 */
export function useScoreChanges(teams: TeamScore[] | undefined) {
  const [seen, setSeen] = useState(teams)
  const [changes, setChanges] = useState<{
    version: number
    by: Record<string, ScoreChange>
  }>({ version: 0, by: {} })
  // Adjusting state while rendering (not in an effect): React re-renders straight away.
  if (teams !== seen) {
    setSeen(teams)
    if (seen && teams) {
      const version = changes.version + 1
      const fresh: Record<string, ScoreChange> = {}
      for (const t of teams) {
        const was = seen.find((x) => x.team_id === t.team_id)
        if (!was) continue
        const points = t.points - was.points
        const ranks = was.rank - t.rank
        if (points !== 0 || ranks !== 0)
          fresh[t.team_id] = { key: version, points, ranks }
      }
      if (Object.keys(fresh).length > 0) {
        setChanges({ version, by: { ...changes.by, ...fresh } })
      }
    }
  }
  useEffect(() => {
    if (Object.keys(changes.by).length === 0) return
    const timer = setTimeout(() => setChanges((c) => ({ ...c, by: {} })), SHOW_MS)
    return () => clearTimeout(timer)
  }, [changes])
  return changes.by
}
