import { m } from 'motion/react'

/** "Correct!" slammed onto your answer card, at an angle, like a rubber stamp. */
export function VerdictStamp({ label }: { label: string }) {
  return (
    <m.span
      aria-hidden="true"
      data-testid="verdict-stamp"
      className="pointer-events-none absolute -top-4 right-3 z-10 rounded-base border-3 border-border bg-main px-3 py-1 text-2xl font-heading tracking-wide text-main-foreground uppercase shadow-shadow"
      initial={{ scale: 3, rotate: -24, opacity: 0 }}
      animate={{ scale: 1, rotate: -8, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 520, damping: 16 }}
    >
      {label}
    </m.span>
  )
}
