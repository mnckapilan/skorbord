import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { CatalogueSection } from '@/components/admin/CatalogueSection'
import { DeleteGameButton } from '@/components/admin/DeleteGameButton'
import { ClockSection } from '@/components/admin/ClockSection'
import { JudgingSection } from '@/components/admin/JudgingSection'
import { PointsSection } from '@/components/admin/PointsSection'
import { JoinCodeSection } from '@/components/admin/JoinCodeSection'
import { TeamsSection } from '@/components/admin/TeamsSection'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { Button, buttonVariants } from '@/components/ui/button'
import { adminQuery, gameQuery } from '@/lib/queries'
import { ApiError } from '@/lib/api'
import {
  forgetAdminToken,
  getAdminToken,
  isTokenShaped,
  setAdminToken,
} from '@/lib/session'
import { copyLink } from '@/lib/share'

/** `#token=...` in the URL hash lets the host open admin on another device. */
function hashToken(hash: string): string | null {
  const token = new URLSearchParams(hash.replace(/^#/, '')).get('token')
  return token && isTokenShaped(token) ? token : null
}

const NOT_ADMIN =
  "This phone doesn't hold a valid admin link for this game. Ask the host for one."

export function Admin() {
  const { gameId = '' } = useParams()
  const { hash, pathname } = useLocation()
  const navigate = useNavigate()
  const fromHash = hashToken(hash)
  const token = fromHash ?? getAdminToken(gameId)

  useEffect(() => {
    if (fromHash) setAdminToken(gameId, fromHash)
    if (hash) void navigate(pathname, { replace: true }) // never leave a token in the URL bar
  }, [fromHash, hash, gameId, pathname, navigate])

  const admin = useQuery({ ...adminQuery(gameId, token ?? ''), enabled: token !== null })
  const game = useQuery(gameQuery(gameId))
  const rejected = admin.error instanceof ApiError && admin.error.status === 403

  useEffect(() => {
    if (rejected) forgetAdminToken(gameId)
  }, [rejected, gameId])

  if (token === null || rejected) return <ErrorScreen title="Admin" message={NOT_ADMIN} />
  const error = admin.error ?? game.error
  if (error) return <ErrorScreen title="Admin" message={error.message} />
  if (!admin.data || !game.data) return <Screen title="Admin" />

  const { teams } = admin.data
  const adminLink = `${window.location.origin}/g/${gameId}/admin#token=${token}`

  return (
    <Screen
      title="Admin"
      aside={
        <Link to="/" className={buttonVariants({ variant: 'neutral' })}>
          All games
        </Link>
      }
    >
      <JoinCodeSection code={admin.data.join_code} />
      <ClockSection game={game.data} token={token} hasTeams={teams.length > 0} />
      <JudgingSection game={game.data} teams={teams} token={token} />
      <PointsSection gameId={gameId} token={token} teams={teams} />
      <TeamsSection view={admin.data} gameId={gameId} token={token} />
      <CatalogueSection gameId={gameId} token={token} />
      <Button
        variant="neutral"
        className="w-full"
        onClick={() => void copyLink(adminLink, 'Admin link')}
      >
        Copy admin link
      </Button>
      <DeleteGameButton gameId={gameId} token={token} />
    </Screen>
  )
}
