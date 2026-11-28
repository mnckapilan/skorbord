import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Bottom bar holding the screen's one primary action. `aboveTabs` leaves room for the TabBar. */
export function StickyBar({
  children,
  aboveTabs = false,
}: {
  children: ReactNode
  aboveTabs?: boolean
}) {
  return (
    <div
      className={cn(
        'fixed inset-x-0 z-30 border-t-3 border-border bg-background p-4',
        aboveTabs
          ? 'bottom-[calc(4rem+env(safe-area-inset-bottom))]'
          : 'bottom-0 pb-[max(1rem,env(safe-area-inset-bottom))]',
      )}
    >
      <div className="mx-auto flex max-w-lg flex-col gap-2">{children}</div>
    </div>
  )
}
