import { cn } from '@/lib/utils'

/** An L-shaped hex key, spinning: "we're working on it". */
export function AllenKey({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={3}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn('size-4 motion-safe:animate-spin', className)}
    >
      <path d="M7 4v11a3 3 0 0 0 3 3h9" />
    </svg>
  )
}
