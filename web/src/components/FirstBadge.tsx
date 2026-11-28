import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

/** "First!": the team that got a race right before anyone else (ties share it). */
export function FirstBadge({ className }: { className?: string }) {
  return (
    <Badge className={cn('bg-main text-main-foreground uppercase', className)}>
      First!
    </Badge>
  )
}
