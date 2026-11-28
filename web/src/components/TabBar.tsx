import { NavLink } from 'react-router-dom'
import { getAdminToken, getSession } from '@/lib/session'
import { cn } from '@/lib/utils'

/**
 * Tabs for one game's top-level screens (GameLayout hides them once you drill into a round,
 * a challenge or the results). Team only for its players, Admin only for whoever holds its
 * admin token.
 */
export function TabBar({ gameId }: { gameId: string }) {
  const base = `/g/${gameId}`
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
      className="fixed inset-x-0 bottom-0 z-40 border-t-3 border-border bg-brand pb-[env(safe-area-inset-bottom)] text-brand-foreground"
    >
      <ul className="flex h-16">
        {tabs.map((tab) => (
          <li key={tab.to} className="flex-1">
            <NavLink
              to={tab.to}
              end={tab.end}
              className={({ isActive }) =>
                cn(
                  'flex h-full items-center justify-center border-border text-lg font-heading transition-colors',
                  isActive
                    ? 'border-x-3 bg-main text-main-foreground'
                    : 'active:bg-white/20',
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
