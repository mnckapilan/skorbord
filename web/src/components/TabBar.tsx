import { NavLink, useLocation } from 'react-router-dom'
import { getAdminToken, getSession } from '@/lib/session'
import { cn } from '@/lib/utils'

/** Tabs for one game. Team only for its players, Admin only for whoever holds its admin token. */
export function TabBar({ gameId }: { gameId: string }) {
  const base = `/g/${gameId}`
  const { pathname } = useLocation()
  // Rounds and challenges live under Play, so keep that tab lit while drilling in.
  const inPlay = pathname === base || /^\/g\/[^/]+\/(r|c)\//.test(pathname)
  const tabs = [
    { to: base, label: 'Play', end: true },
    ...(getSession()?.gameId === gameId
      ? [{ to: `${base}/team`, label: 'Team', end: false }]
      : []),
    { to: `${base}/board`, label: 'Board', end: false },
    ...(getAdminToken(gameId)
      ? [{ to: `${base}/admin`, label: 'Admin', end: false }]
      : []),
  ]
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 border-t-3 border-border bg-secondary-background pb-[env(safe-area-inset-bottom)]"
    >
      <ul className="flex h-16">
        {tabs.map((tab) => (
          <li key={tab.to} className="flex-1">
            <NavLink
              to={tab.to}
              end={tab.end}
              className={({ isActive }) =>
                cn(
                  'flex h-full items-center justify-center border-border text-lg font-heading',
                  (tab.to === base ? inPlay : isActive) ? 'bg-main' : 'active:bg-main/50',
                )
              }
            >
              {tab.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
