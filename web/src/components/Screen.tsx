import type { ReactNode } from 'react'

export function Screen({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <main className="mx-auto max-w-lg space-y-4 px-4 pt-[max(1rem,env(safe-area-inset-top))] pb-48">
      <h1 className="text-3xl">{title}</h1>
      {children}
    </main>
  )
}
