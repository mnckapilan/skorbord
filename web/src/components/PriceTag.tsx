import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** A yellow shelf tag with a punched hole: answers, points and hints wear it. */
export function PriceTag({
  children,
  className,
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        'relative inline-flex items-baseline gap-x-2 rounded-base border-3 border-border bg-main py-1 pr-3 pl-7 font-heading text-main-foreground shadow-shadow',
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="absolute top-1/2 left-2 size-3 -translate-y-1/2 rounded-full border-2 border-border bg-background"
      />
      {children}
    </span>
  )
}
