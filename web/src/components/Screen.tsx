import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

/** A page: optional back link, a title with an optional aside on the right, then content. */
export function Screen({
  title,
  back,
  aside,
  children,
}: {
  title: string
  back?: { to: string; label: string }
  aside?: ReactNode
  children?: ReactNode
}) {
  return (
    <main className="mx-auto max-w-lg space-y-4 px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-48">
      {back && (
        <Link to={back.to} className="inline-block py-3 underline">
          ← {back.label}
        </Link>
      )}
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl">{title}</h1>
        {aside}
      </div>
      {children}
    </main>
  )
}
