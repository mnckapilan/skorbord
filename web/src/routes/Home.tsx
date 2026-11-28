import { useQuery } from '@tanstack/react-query'
import { m } from 'motion/react'
import { Link, Navigate } from 'react-router-dom'
import { buttonVariants } from '@/components/ui/button'
import { Wordmark } from '@/components/Wordmark'
import { gameQuery } from '@/lib/queries'
import { adminGameIds, getSession } from '@/lib/session'
import { cn } from '@/lib/utils'

function AdminGameLink({ gameId }: { gameId: string }) {
  const { data } = useQuery(gameQuery(gameId))
  return (
    <Link
      to={`/g/${gameId}/admin`}
      className={buttonVariants({ variant: 'neutral', className: 'w-full' })}
    >
      {data?.title ?? gameId}
    </Link>
  )
}

/** Team colours (the server's palette) for the stripe on the card. */
const STRIPE = ['#ff6b6b', '#69db7c', '#da77f2', '#ff922b', '#38d9a9', '#f783ac']

/** Flat-pack bits drifting behind the card: [classes, size, top, left, delay]. */
const BITS: [string, string, string, string, number][] = [
  ['rounded-full bg-main', 'size-14', '3%', '6%', 0],
  ['bg-[#ff6b6b] rotate-12', 'size-10', '5%', '78%', 0.6],
  ['bg-[#38d9a9] rotate-45', 'size-8', '46%', '-3%', 1.5],
  ['rounded-full bg-[#69db7c]', 'size-9', '76%', '91%', 1.2],
  ['bg-main -rotate-6', 'size-12', '89%', '8%', 0.3],
  ['rounded-full bg-[#da77f2]', 'size-7', '93%', '72%', 0.9],
]

export function Home() {
  const session = getSession()
  if (session) return <Navigate to={`/g/${session.gameId}`} replace />

  const games = adminGameIds()
  return (
    <main className="relative flex min-h-dvh flex-col justify-center overflow-hidden bg-brand px-5 pt-[max(4.5rem,env(safe-area-inset-top))] pb-[max(4.5rem,env(safe-area-inset-bottom))]">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        {BITS.map(([shape, size, top, left, delay], i) => (
          <m.span
            key={i}
            className={cn(
              'absolute block border-3 border-border shadow-shadow motion-safe:animate-drift',
              shape,
              size,
            )}
            style={{ top, left, animationDelay: `${delay}s` }}
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{
              type: 'spring',
              stiffness: 260,
              damping: 14,
              delay: 0.1 + i * 0.07,
            }}
          />
        ))}
      </div>

      <div className="relative mx-auto flex w-full max-w-sm flex-col gap-8">
        <m.div
          className="rounded-base border-3 border-border bg-main px-5 pt-5 pb-6 shadow-[8px_8px_0_0_var(--border)]"
          initial={{ y: 120, rotate: 8, opacity: 0 }}
          animate={{ y: 0, rotate: -2, opacity: 1 }}
          transition={{ type: 'spring', stiffness: 200, damping: 16 }}
        >
          <div className="flex items-center justify-between text-xs font-heading tracking-widest uppercase">
            <span className="rounded-base border-2 border-border bg-brand px-2 py-0.5 text-brand-foreground">
              Game night
            </span>
            <span>Art. 004.12</span>
          </div>

          <Wordmark className="mt-7 text-[clamp(3rem,15vw,4.25rem)]" />

          <p className="mt-3 text-center text-lg font-heading">
            The in-store team quiz race
          </p>

          <div className="mt-5 flex h-4 overflow-hidden rounded-base border-3 border-border">
            {STRIPE.map((c, i) => (
              <m.span
                key={c}
                className="h-full flex-1 origin-left"
                style={{ backgroundColor: c }}
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ delay: 1.1 + i * 0.07, duration: 0.25, ease: 'easeOut' }}
              />
            ))}
          </div>

          <dl className="mt-5 grid grid-cols-3 gap-2 text-center">
            {[
              ['3', 'teams'],
              ['4', 'players'],
              ['90', 'minutes'],
            ].map(([n, label]) => (
              <div
                key={label}
                className="rounded-base border-3 border-border bg-secondary-background py-2"
              >
                <dt className="sr-only">{label}</dt>
                <dd>
                  <span className="block text-2xl leading-none font-heading">{n}</span>
                  <span className="text-xs tracking-wider uppercase">{label}</span>
                </dd>
              </div>
            ))}
          </dl>
        </m.div>

        <m.nav
          aria-label="Start"
          className="flex flex-col gap-4"
          initial={{ y: 40, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.5, type: 'spring', stiffness: 260, damping: 20 }}
        >
          <Link
            to="/join"
            className={buttonVariants({ size: 'xl', className: 'w-full' })}
          >
            Join a game
          </Link>
          <Link
            to="/new"
            className={buttonVariants({
              variant: 'neutral',
              size: 'xl',
              className: 'w-full',
            })}
          >
            Create a game
          </Link>
          <p className="text-center text-brand-foreground">
            Got a join link from your host? Just open it.
          </p>
        </m.nav>

        {games.length > 0 && (
          <section className="space-y-3">
            <h2 className="text-xl text-brand-foreground">Your games</h2>
            {games.map((id) => (
              <AdminGameLink key={id} gameId={id} />
            ))}
          </section>
        )}
      </div>
    </main>
  )
}
