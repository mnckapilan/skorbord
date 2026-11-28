import { use, type ReactNode } from 'react'
import { InGameBar } from '@/lib/gameBar'
import { cn } from '@/lib/utils'

/** A page: a title with an optional aside on the right, then content. */
export function Screen({
  title,
  aside,
  children,
}: {
  title: string
  aside?: ReactNode
  children?: ReactNode
}) {
  const inGameBar = use(InGameBar)
  return (
    <main
      className={cn(
        'mx-auto max-w-lg space-y-4 px-4 pb-48',
        inGameBar ? 'pt-4' : 'pt-[max(1rem,env(safe-area-inset-top))]',
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl">{title}</h1>
        {aside}
      </div>
      {children}
    </main>
  )
}
