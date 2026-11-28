import { TeamDot } from '@/components/TeamChips'
import { Card, CardContent } from '@/components/ui/card'
import type { Adjustment, PublicRound, TeamView } from '@/lib/api'
import type { TeamBreakdown } from '@/lib/recap'

const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0')

/** Where each team's points came from: a column per round, then hints, the host and the total. */
export function Breakdown({
  rows,
  rounds,
  adjustments,
  teams,
}: {
  rows: TeamBreakdown[]
  rounds: PublicRound[]
  adjustments: Adjustment[]
  teams: TeamView[]
}) {
  const hints = rows.some((r) => r.hints > 0)
  const host = rows.some((r) => r.host !== 0)
  const title = (id: string) => rounds.find((r) => r.id === id)?.title ?? id
  return (
    <section aria-labelledby="breakdown" className="space-y-2">
      <h2 id="breakdown" className="text-xl">
        How the points add up
      </h2>
      <Card className="py-4">
        <CardContent className="overflow-x-auto px-4">
          <table className="w-full text-sm tabular-nums">
            <thead>
              <tr className="border-b-3 border-border text-left">
                <th scope="col" className="py-2 pr-2 font-heading">
                  Team
                </th>
                {rows[0]?.rounds.map((r) => (
                  <th
                    key={r.roundId}
                    scope="col"
                    className="px-1 py-2 text-right font-heading"
                  >
                    {title(r.roundId)}
                  </th>
                ))}
                {hints && (
                  <th scope="col" className="px-1 py-2 text-right font-heading">
                    Hints
                  </th>
                )}
                {host && (
                  <th scope="col" className="px-1 py-2 text-right font-heading">
                    Host
                  </th>
                )}
                <th scope="col" className="py-2 pl-1 text-right font-heading">
                  Total
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.team.id}
                  className="border-b-2 border-border/20 last:border-0"
                >
                  <th scope="row" className="py-2 pr-2 text-left font-heading">
                    <span className="flex items-center gap-1.5">
                      <TeamDot color={row.team.color} />
                      {row.team.name}
                    </span>
                  </th>
                  {row.rounds.map((r) => (
                    <td key={r.roundId} className="px-1 py-2 text-right">
                      {r.points}
                    </td>
                  ))}
                  {hints && (
                    <td className="px-1 py-2 text-right">
                      {row.hints ? `−${row.hints}` : '0'}
                    </td>
                  )}
                  {host && <td className="px-1 py-2 text-right">{signed(row.host)}</td>}
                  <td className="py-2 pl-1 text-right text-lg font-heading">
                    {row.total}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
      {adjustments.length > 0 && (
        <ul aria-label="Points from the host" className="space-y-1 text-sm">
          {adjustments.map((a) => {
            const team = teams.find((t) => t.id === a.team_id)
            return (
              <li key={a.id} className="flex items-center gap-2">
                {team && <TeamDot color={team.color} />}
                <span className="font-heading tabular-nums">{signed(a.points)}</span>
                <span>
                  {team?.name ?? 'A team'}: {a.reason}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
