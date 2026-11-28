import { m } from 'motion/react'
import { cn } from '@/lib/utils'

const LETTERS = ['S', 'K', 'O', 'R', 'B', 'O', 'R', 'D'] as const

/**
 * SKÖRBÖRD: the letters drop in one by one, then the dots on each Ö bounce into place and keep
 * bobbing. Screen readers just hear "Skorbord".
 */
export function Wordmark({ className }: { className?: string }) {
  return (
    <h1
      aria-label="Skorbord"
      className={cn(
        'flex justify-center leading-none font-heading tracking-tight select-none',
        className,
      )}
    >
      {LETTERS.map((letter, i) => (
        <m.span
          key={i}
          aria-hidden="true"
          className={cn('relative inline-block', letter === 'O' && 'text-brand')}
          initial={{ y: -80, opacity: 0, rotate: i % 2 ? 12 : -12 }}
          animate={{ y: 0, opacity: 1, rotate: 0 }}
          transition={{
            type: 'spring',
            stiffness: 420,
            damping: 14,
            delay: 0.25 + i * 0.06,
          }}
        >
          {letter}
          {letter === 'O' && <Umlaut delay={0.9 + i * 0.06} />}
        </m.span>
      ))}
    </h1>
  )
}

function Umlaut({ delay }: { delay: number }) {
  return (
    <span className="absolute inset-x-0 -top-[0.14em] flex justify-center gap-[0.16em]">
      {[0, 1].map((d) => (
        <m.span
          key={d}
          className="block size-[0.17em] rounded-full border-2 border-border bg-urgent"
          initial={{ y: -40, scale: 0 }}
          animate={{ y: [null, 0, -6, 0], scale: 1 }}
          transition={{
            y: {
              delay: delay + d * 0.08,
              duration: 1.6,
              times: [0, 0.25, 0.6, 1],
              repeat: Infinity,
              repeatDelay: 1.4,
            },
            scale: {
              delay: delay + d * 0.08,
              type: 'spring',
              stiffness: 500,
              damping: 12,
            },
          }}
        />
      ))}
    </span>
  )
}
