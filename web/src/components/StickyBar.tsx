import { use, type ReactNode } from 'react'
import { ShowsTabs } from '@/lib/gameBar'
import { cn } from '@/lib/utils'

/**
 * Bottom bar holding the screen's one real send (an answer, a photo, the host's clock). Links
 * don't go here. It sits above the TabBar on the few screens that show both.
 */
export function StickyBar({ children }: { children: ReactNode }) {
  const aboveTabs = use(ShowsTabs)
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
