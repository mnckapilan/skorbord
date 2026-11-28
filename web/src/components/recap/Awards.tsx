import {
  Lightbulb,
  RotateCcw,
  Star,
  Tag,
  Target,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { TeamDot } from '@/components/TeamChips'
import type { Award } from '@/lib/recap'

const ICONS: Record<string, LucideIcon> = {
  races: Zap,
  guesses: Target,
  hunts: Tag,
  mvp: Star,
  persistence: RotateCcw,
  hints: Lightbulb,
}

/** The awards, side by side: swipe through them. */
export function Awards({ awards }: { awards: Award[] }) {
  if (awards.length === 0) return null
  return (
    <section aria-labelledby="awards" className="space-y-2">
      <h2 id="awards" className="text-xl">
        Awards
      </h2>
      <ul className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pt-1 pb-3">
        {awards.map((a) => {
          const Icon = ICONS[a.id] ?? Star
          return (
            <li
              key={a.id}
              aria-label={`${a.title}: ${a.who}`}
              className="flex w-52 shrink-0 snap-start flex-col gap-2 rounded-base border-3 border-border bg-secondary-background p-4 shadow-shadow"
            >
              <span className="flex size-10 items-center justify-center rounded-base border-3 border-border bg-main">
                <Icon aria-hidden="true" className="size-5" />
              </span>
              <span className="text-sm tracking-wide uppercase">{a.title}</span>
              <span className="flex items-center gap-1.5 text-lg leading-tight font-heading">
                {a.colors.map((c, i) => (
                  <TeamDot key={`${c}-${i}`} color={c} />
                ))}
                {a.who}
              </span>
              <span className="mt-auto text-sm">{a.stat}</span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
