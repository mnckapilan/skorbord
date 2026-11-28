import { ChevronLeft } from 'lucide-react'
import { Link } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'

/** Back to the home page, for the screens you reach from it (create, join with a code). */
export function BackHome() {
  return (
    <Link
      to="/"
      aria-label="Back to Home"
      className={buttonVariants({
        variant: 'neutral',
        size: 'sm',
        className: 'gap-0.5 pr-3 pl-1.5 [&_svg]:size-5',
      })}
    >
      <ChevronLeft aria-hidden="true" />
      Home
    </Link>
  )
}
