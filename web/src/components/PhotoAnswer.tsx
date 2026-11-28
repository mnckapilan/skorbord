import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Camera, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { toast } from '@/components/ui/toast'
import { SendStatus } from '@/components/SendStatus'
import { type Clock, uploadPhoto } from '@/lib/api'
import { sameItems, useRequestIds } from '@/lib/requestId'
import { resizePhoto } from '@/lib/photo'

type Picked = { blob: Blob; url: string }

/** One slot per photo; preview URLs are revoked when replaced or on unmount. */
function usePicked(count: number) {
  const [picked, setPicked] = useState<(Picked | null)[]>(() =>
    Array.from({ length: count }, () => null),
  )
  const current = useRef(picked)
  useEffect(
    () => () => {
      for (const p of current.current) if (p) URL.revokeObjectURL(p.url)
    },
    [],
  )
  const pick = (slot: number, blob: Blob | null) => {
    const old = current.current[slot]
    if (old) URL.revokeObjectURL(old.url)
    const next = [...current.current]
    next[slot] = blob ? { blob, url: URL.createObjectURL(blob) } : null
    current.current = next
    setPicked(next)
  }
  return [picked, pick] as const
}

/** "Photo 2 of 2: Teammate sitting on it", or nothing for a single photo. */
const slotName = (labels: (string | null)[], slot: number) =>
  labels.length > 1
    ? `Photo ${slot + 1} of ${labels.length}${labels[slot] ? `: ${labels[slot]}` : ''}`
    : null

/**
 * Take (or pick) the photo(s) a challenge asks for, shrink them on the phone, preview them,
 * then upload them together with progress. A failed upload keeps the photos so "Try again"
 * doesn't need new ones.
 */
export function PhotoAnswer({
  token,
  challengeId,
  labels = [null],
  sendLabel,
  onSent,
  round,
}: {
  token: string
  challengeId: string
  /** What each photo should show, in order; [null] for a single photo. */
  labels?: (string | null)[]
  /** Extra words on the send button, e.g. "one try". */
  sendLabel?: string
  onSent?: () => void
  /** The round this is for, to warn when a stuck upload is running out of time. */
  round?: { gameId: string; clock: Clock }
}) {
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const target = useRef(0)
  const [picked, setBlob] = usePicked(labels.length)
  const [preparing, setPreparing] = useState<number | null>(null)
  const [prepareError, setPrepareError] = useState<string | null>(null)
  const [progress, setProgress] = useState(0)
  const several = labels.length > 1

  // The same photos sent again after a failure are a resend: they can't be stored twice.
  const ids = useRequestIds<Blob[]>(sameItems)
  const upload = useMutation({
    mutationFn: (photos: Blob[]) => {
      setProgress(0)
      return uploadPhoto(token, challengeId, photos, setProgress, ids.for(photos))
    },
    onSuccess: () => {
      ids.done()
      onSent?.()
      toast.add({ title: several ? 'Photos sent' : 'Photo sent', type: 'success' })
    },
    onSettled: () => queryClient.invalidateQueries(),
  })

  const nextEmpty = picked.findIndex((p) => p === null)
  const ready = picked.filter((p): p is Picked => p !== null)
  const complete = nextEmpty === -1

  const choose = (slot: number) => {
    target.current = slot
    input.current?.click()
  }

  const onPick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = '' // picking the same file again still fires a change
    if (!file) return
    const slot = target.current
    upload.reset()
    setPrepareError(null)
    setPreparing(slot)
    try {
      setBlob(slot, await resizePhoto(file))
    } catch (err) {
      setBlob(slot, null)
      setPrepareError(err instanceof Error ? err.message : "Couldn't read that photo.")
    } finally {
      setPreparing(null)
    }
  }

  const percent = Math.round(progress * 100)
  const busy = preparing !== null || upload.isPending

  return (
    <div className="space-y-3">
      <input
        ref={input}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        aria-label="Photo"
        data-testid="photo-input"
        onChange={(e) => void onPick(e)}
      />
      {labels.map((_, slot) => {
        const shot = picked[slot]
        const name = slotName(labels, slot)
        if (shot) {
          return (
            <div key={slot} className="space-y-2">
              {name && <p className="font-heading">{name}</p>}
              <img
                src={shot.url}
                alt={name ?? 'What you took, ready to send'}
                className="w-full rounded-base border-3 border-border object-contain"
              />
              <Button
                variant="neutral"
                className="w-full"
                disabled={busy}
                onClick={() => choose(slot)}
              >
                <RotateCcw aria-hidden="true" />{' '}
                {several ? `Retake photo ${slot + 1}` : 'Retake'}
              </Button>
            </div>
          )
        }
        // Empty slots are filled in order: only the next one is tappable.
        if (slot !== nextEmpty) {
          return (
            <p
              key={slot}
              className="rounded-base border-3 border-dashed border-border p-4"
            >
              {name}
            </p>
          )
        }
        return (
          <button
            key={slot}
            type="button"
            onClick={() => choose(slot)}
            disabled={busy}
            className="flex aspect-4/3 w-full flex-col items-center justify-center gap-3 rounded-base border-3 border-dashed border-border p-4 text-center"
          >
            <Camera aria-hidden="true" className="size-16" />
            <span className="font-heading">
              {preparing === slot
                ? 'Getting your photo ready…'
                : name
                  ? `Tap to take ${name.charAt(0).toLowerCase()}${name.slice(1)}`
                  : 'Tap to take a photo'}
            </span>
          </button>
        )
      })}

      {upload.isPending && !upload.isPaused && (
        <div
          role="progressbar"
          aria-label="Upload progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-4 overflow-hidden rounded-base border-3 border-border"
        >
          <div className="h-full bg-main" style={{ width: `${percent}%` }} />
        </div>
      )}
      {prepareError && <p role="alert">{prepareError}</p>}
      <SendStatus send={upload} what={several ? 'photos' : 'photo'} round={round} />

      <StickyBar aboveTabs>
        {complete ? (
          <Button
            size="xl"
            className="w-full"
            disabled={busy}
            onClick={() => upload.mutate(ready.map((p) => p.blob))}
          >
            {upload.isPaused
              ? 'Waiting for connection…'
              : upload.isPending
                ? `Uploading… ${percent}%`
                : upload.isError
                  ? 'Try again'
                  : `${several ? 'Send photos' : 'Send photo'}${sendLabel ? ` · ${sendLabel}` : ''}`}
          </Button>
        ) : (
          <Button
            size="xl"
            className="w-full"
            disabled={busy}
            onClick={() => choose(nextEmpty)}
          >
            <Camera aria-hidden="true" />{' '}
            {several ? `Take photo ${nextEmpty + 1}` : 'Take photo'}
          </Button>
        )}
      </StickyBar>
    </div>
  )
}
