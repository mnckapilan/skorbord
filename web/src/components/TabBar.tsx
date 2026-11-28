import { NavLink } from 'react-router-dom'
import { cn } from '@/lib/utils'

const tabs = [
  { to: '/', label: 'Play', end: true },
  { to: '/board', label: 'Board', end: false },
  { to: '/team', label: 'Team', end: false },
]

export function TabBar() {
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-40 border-t-3 border-border bg-secondary-background pb-[env(safe-area-inset-bottom)]"
    >
      <ul className="grid h-16 grid-cols-3">
        {tabs.map((tab) => (
          <li key={tab.to} className="contents">
            <NavLink
              to={tab.to}
              end={tab.end}
              className={({ isActive }) =>
                cn(
                  'flex items-center justify-center border-border text-lg font-heading [&:not(:last-child)]:border-r-3',
                  isActive ? 'bg-main' : 'active:bg-main/50',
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
