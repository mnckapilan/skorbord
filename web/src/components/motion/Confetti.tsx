import { m, useReducedMotion } from 'motion/react'
import { useMemo } from 'react'
import { jitter } from '@/lib/motion'

const COLORS = ['var(--main)', 'var(--brand)', '#ffffff']
const PIECES = 28

/**
 * A one-shot burst of bordered squares from the middle of the screen. Remount it (new `key`)
 * to fire again. Nothing for people who asked for less motion.
 */
export function Confetti({ color }: { color?: string }) {
  const reduce = useReducedMotion()
  const pieces = useMemo(
    () =>
      Array.from({ length: PIECES }, (_, i) => {
        const angle = (i / PIECES) * Math.PI * 2 + jitter(i, 1) * 0.4
        const reach = 120 + jitter(i, 2) * 140
        return {
          x: Math.cos(angle) * reach,
          y: Math.sin(angle) * reach * 0.7 - 120,
          rotate: (jitter(i, 3) - 0.5) * 720,
          size: 10 + Math.round(jitter(i, 4) * 8),
          color: color && i % 2 === 0 ? color : COLORS[i % COLORS.length],
          delay: jitter(i, 5) * 0.08,
        }
      }),
    [color],
  )
  if (reduce) return null
  return (
    <div
      aria-hidden="true"
      data-testid="confetti"
      className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center overflow-hidden"
    >
      {pieces.map((p, i) => (
        <m.span
          key={i}
          className="absolute rounded-[2px] border-2 border-border"
          style={{ width: p.size, height: p.size, backgroundColor: p.color }}
          initial={{ x: 0, y: 0, rotate: 0, opacity: 1, scale: 0.4 }}
          animate={{
            x: p.x,
            y: [0, p.y, p.y + 420],
            rotate: p.rotate,
            opacity: [1, 1, 0],
            scale: 1,
          }}
          transition={{
            duration: 1.6,
            delay: p.delay,
            ease: 'easeOut',
            times: [0, 0.35, 1],
          }}
        />
      ))}
    </div>
  )
}
