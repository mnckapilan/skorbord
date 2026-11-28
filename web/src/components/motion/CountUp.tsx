import { animate, m, useMotionValue, useReducedMotion, useTransform } from 'motion/react'
import { useEffect } from 'react'

/** A number that counts to its new value instead of jumping (the first value shows as is). */
export function CountUp({ value, className }: { value: number; className?: string }) {
  const reduce = useReducedMotion()
  const shown = useMotionValue(value)
  const rounded = useTransform(shown, (v) => Math.round(v))
  useEffect(() => {
    const controls = animate(shown, value, {
      duration: reduce ? 0 : 0.9,
      ease: 'easeOut',
    })
    return () => controls.stop()
  }, [shown, value, reduce])
  return <m.span className={className}>{rounded}</m.span>
}
