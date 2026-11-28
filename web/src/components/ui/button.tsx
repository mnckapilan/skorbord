import { Button as ButtonPrimitive } from '@base-ui/react/button'
import { cva, type VariantProps } from 'class-variance-authority'

import * as React from 'react'

import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center whitespace-nowrap rounded-base text-base font-heading ring-offset-white transition-all gap-2 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-black focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 data-disabled:pointer-events-none data-disabled:opacity-50',
  {
    variants: {
      variant: {
        default:
          'text-main-foreground bg-main border-3 border-border shadow-shadow active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
        noShadow: 'text-main-foreground bg-main border-3 border-border',
        neutral:
          'bg-secondary-background text-foreground border-3 border-border shadow-shadow active:translate-x-boxShadowX active:translate-y-boxShadowY active:shadow-none',
        reverse:
          'text-main-foreground bg-main border-3 border-border active:translate-x-reverseBoxShadowX active:translate-y-reverseBoxShadowY active:shadow-shadow',
      },
      size: {
        default: 'h-14 px-5 text-lg',
        xs: 'h-8 gap-1.5 px-2.5 text-xs [&_svg]:size-3.5',
        sm: 'h-10 px-3 text-sm',
        lg: 'h-14 px-8 text-lg',
        xl: 'h-16 px-8 text-xl',
        icon: 'size-12',
        'icon-xs': 'size-8 [&_svg]:size-3.5',
        'icon-sm': 'size-10',
        'icon-lg': 'size-14',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  },
)

function Button({
  className,
  variant,
  size,
  ...props
}: React.ComponentProps<typeof ButtonPrimitive> & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
