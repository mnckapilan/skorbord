import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { ClockSection } from '@/components/admin/ClockSection'
import { TeamsSection } from '@/components/admin/TeamsSection'
import { ErrorScreen } from '@/components/ErrorScreen'
import { Screen } from '@/components/Screen'
import { Button } from '@/components/ui/button'
import { adminQuery, gameQuery } from '@/lib/queries'
import { getAdminToken, setAdminToken } from '@/lib/session'
import { copyLink } from '@/lib/share'

/** `#token=...` in the URL hash lets the host open admin on another device. */
function hashToken(hash: string): string | null {
  return new URLSearchParams(hash.replace(/^#/, '')).get('token')
}

export function Admin() {
  const { gameId = '' } = useParams()
  const { hash, pathname } = useLocation()
  const navigate = useNavigate()
  const fromHash = hashToken(hash)
  const token = fromHash ?? getAdminToken(gameId)

  useEffect(() => {
    if (fromHash) {
      setAdminToken(gameId, fromHash)
      void navigate(pathname, { replace: true })
    }
  }, [fromHash, gameId, pathname, navigate])

  const admin = useQuery({ ...adminQuery(gameId, token ?? ''), enabled: token !== null })
  const game = useQuery(gameQuery(gameId))

  if (token === null) {
    return (
      <ErrorScreen
        title="Admin"
        message="This phone doesn't hold the admin link for this game."
      />
    )
  }
  const error = admin.error ?? game.error
  if (error) return <ErrorScreen title="Admin" message={error.message} />
  if (!admin.data || !game.data) return <Screen title="Admin" />

  const { teams } = admin.data
  const adminLink = `${window.location.origin}/g/${gameId}/admin#token=${token}`

  return (
    <Screen title="Admin">
      <ClockSection game={game.data} token={token} hasTeams={teams.length > 0} />
      <TeamsSection teams={teams} gameId={gameId} token={token} />
      <Button
        variant="neutral"
        className="w-full"
        onClick={() => void copyLink(adminLink, 'Admin link')}
      >
        Copy admin link
      </Button>
    </Screen>
  )
}
