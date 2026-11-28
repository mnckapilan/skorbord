import { useQuery } from '@tanstack/react-query'
import { Link, Navigate } from 'react-router-dom'
import { Screen } from '@/components/Screen'
import { StickyBar } from '@/components/StickyBar'
import { buttonVariants } from '@/components/ui/button'
import { gameQuery } from '@/lib/queries'
import { adminGameIds, getSession } from '@/lib/session'

function AdminGameLink({ gameId }: { gameId: string }) {
  const { data } = useQuery(gameQuery(gameId))
  return (
    <Link
      to={`/g/${gameId}/admin`}
      className={buttonVariants({ variant: 'neutral', className: 'w-full' })}
    >
      {data?.title ?? gameId}
    </Link>
  )
}

export function Home() {
  const session = getSession()
  if (session) return <Navigate to={`/g/${session.gameId}`} replace />

  const games = adminGameIds()
  return (
    <Screen title="Skorbord">
      <p className="text-lg">Got a join link? Open it to join your team.</p>
      {games.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-xl">Your games</h2>
          {games.map((id) => (
            <AdminGameLink key={id} gameId={id} />
          ))}
        </section>
      )}
      <StickyBar>
        <Link to="/new" className={buttonVariants({ size: 'xl', className: 'w-full' })}>
          Create a game
        </Link>
      </StickyBar>
    </Screen>
  )
}
