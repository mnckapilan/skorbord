import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { TeamDot } from '@/components/TeamChips'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { galleryQuery, gameQuery } from '@/lib/queries'

/** Every photo taken (rejected ones too), by challenge. Opens once the game is over. */
export function Gallery() {
  const { gameId = '' } = useParams()
  const game = useQuery(gameQuery(gameId))
  const finished = game.data?.clock.phase === 'finished'
  const gallery = useQuery({ ...galleryQuery(gameId), enabled: finished })
  const back = { to: `/g/${gameId}`, label: 'Play' }

  if (game.isPending) return <Screen title="Loading…" />
  if (game.error) return <ErrorScreen title="Gallery" message={game.error.message} />
  if (!finished) {
    return (
      <Screen title="Gallery" back={back}>
        <p>The gallery opens when the game is over.</p>
      </Screen>
    )
  }
  if (gallery.error)
    return <ErrorScreen title="Gallery" message={gallery.error.message} />
  if (!gallery.data) return <Screen title="Gallery" back={back} />

  const challenges = game.data.rounds.flatMap((round) =>
    round.challenges.map((c, i) => ({ round, challenge: c, number: i + 1 })),
  )
  const teams = new Map(game.data.teams.map((t) => [t.id, t]))

  return (
    <Screen title="Gallery" back={back}>
      {gallery.data.challenges.length === 0 && <p>No photos this game.</p>}
      {gallery.data.challenges.map(({ challenge_id, photos }) => {
        const where = challenges.find((x) => x.challenge.id === challenge_id)
        return (
          <section
            key={challenge_id}
            className="space-y-3"
            aria-label={where?.challenge.prompt}
          >
            <h2 className="text-xl">
              {where
                ? `${where.round.title} · ${where.number}. ${where.challenge.prompt}`
                : challenge_id}
            </h2>
            <ul className="space-y-3">
              {photos.map((photo) => {
                const team = teams.get(photo.team_id)
                return (
                  <li key={photo.submission_id}>
                    <Card>
                      <CardContent className="space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <p className="flex items-center gap-2 font-heading">
                            {team && <TeamDot color={team.color} />}
                            {team?.name ?? 'A team'}
                          </p>
                          {!photo.counted && (
                            <Badge variant="neutral">Didn&apos;t count</Badge>
                          )}
                        </div>
                        {(photo.photo_urls.length
                          ? photo.photo_urls
                          : [photo.photo_url]
                        ).map((url, i, all) => (
                          <img
                            key={url}
                            src={url}
                            alt={`From ${team?.name ?? 'a team'}${all.length > 1 ? ` (photo ${i + 1})` : ''}`}
                            loading="lazy"
                            className="w-full rounded-base border-3 border-border object-contain"
                          />
                        ))}
                      </CardContent>
                    </Card>
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
    </Screen>
  )
}
