import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Button } from '@/components/ui/button'

/** Full-screen photos of one entry, scrolled through top to bottom. Escape or ✕ closes it. */
export function PhotoViewer({
  title,
  urls,
  labels = [],
  onClose,
}: {
  title: string
  urls: string[]
  /** What each photo shows, e.g. "Price tag" (the challenge's photo labels). */
  labels?: string[]
  onClose: () => void
}) {
  const close = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    close.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
    }
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex flex-col bg-foreground"
    >
      <div className="flex items-center justify-between gap-3 p-4 pt-[max(1rem,env(safe-area-inset-top))]">
        <p className="min-w-0 truncate text-lg font-heading text-white">{title}</p>
        <Button
          size="icon-lg"
          variant="neutral"
          aria-label="Close photos"
          className="shrink-0"
          ref={close}
          onClick={onClose}
        >
          <X aria-hidden="true" />
        </Button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto overscroll-contain px-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {urls.map((url, i) => (
          <figure key={url} className="mx-auto max-w-lg space-y-1">
            {labels[i] && (
              <figcaption className="text-sm font-heading text-white">
                {labels[i]}
              </figcaption>
            )}
            <img
              src={url}
              alt={urls.length > 1 ? `${title} (photo ${i + 1})` : title}
              className="w-full rounded-base border-3 border-border bg-secondary-background object-contain"
            />
          </figure>
        ))}
      </div>
    </div>
  )
}
