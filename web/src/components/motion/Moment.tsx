import { AnimatePresence, m } from 'motion/react'
import { useEffect } from 'react'

export type MomentContent = {
  key: string
  kicker: string
  title: string
  tone: 'go' | 'stop'
}

/**
 * A full-screen beat for the big moments (a round starts, time's up). It clears itself and
 * never takes a tap: whatever is under it stays usable.
 */
export function Moment({
  moment,
  onDone,
}: {
  moment: MomentContent | null
  onDone: () => void
}) {
  useEffect(() => {
    if (!moment) return
    const t = setTimeout(onDone, 1800)
    return () => clearTimeout(t)
  }, [moment, onDone])
  return (
    <AnimatePresence>
      {moment && (
        <m.div
          key={moment.key}
          role="status"
          aria-live="assertive"
          className={
            'pointer-events-none fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 px-6 text-center ' +
            (moment.tone === 'go'
              ? 'bg-brand text-brand-foreground'
              : 'bg-urgent text-brand-foreground')
          }
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.3 } }}
        >
          <m.p
            className="text-lg tracking-widest uppercase"
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 0.1 }}
          >
            {moment.kicker}
          </m.p>
          <m.p
            className="rounded-base border-3 border-border bg-main px-6 py-3 text-5xl leading-none font-heading text-main-foreground shadow-shadow"
            initial={{ scale: 2.4, rotate: -8, opacity: 0 }}
            animate={{ scale: 1, rotate: -3, opacity: 1 }}
            transition={{ type: 'spring', stiffness: 500, damping: 18, delay: 0.15 }}
          >
            {moment.title}
          </m.p>
        </m.div>
      )}
    </AnimatePresence>
  )
}
