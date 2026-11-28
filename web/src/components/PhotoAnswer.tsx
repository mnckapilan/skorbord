import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Camera, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { StickyBar } from '@/components/StickyBar'
import { Button } from '@/components/ui/button'
import { toast } from '@/components/ui/toast'
import { uploadPhoto } from '@/lib/api'
import { resizePhoto } from '@/lib/photo'

type Picked = { blob: Blob; url: string }

/** The picked photo and its preview URL; the URL is revoked when replaced or on unmount. */
function usePicked() {
  const [picked, setPicked] = useState<Picked | null>(null)
  const current = useRef<Picked | null>(null)
  useEffect(
    () => () => {
      if (current.current) URL.revokeObjectURL(current.current.url)
    },
    [],
  )
  const pick = (blob: Blob | null) => {
    if (current.current) URL.revokeObjectURL(current.current.url)
    current.current = blob ? { blob, url: URL.createObjectURL(blob) } : null
    setPicked(current.current)
  }
  return [picked, pick] as const
}

/**
 * Take (or pick) a photo, shrink it on the phone, preview it, then upload it with progress.
 * A failed upload keeps the photo so "Try again" doesn't need a new one.
 */
export function PhotoAnswer({
  token,
  challengeId,
}: {
  token: string
  challengeId: string
}) {
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [picked, setBlob] = usePicked()
  const [preparing, setPreparing] = useState(false)
  const [prepareError, setPrepareError] = useState<string | null>(null)
  const [progress, setProgress] = useState(0)

  const upload = useMutation({
    mutationFn: (photo: Blob) => {
      setProgress(0)
      return uploadPhoto(token, challengeId, photo, setProgress)
    },
    onSuccess: () => toast.add({ title: 'Photo locked in', type: 'success' }),
    onSettled: () => queryClient.invalidateQueries(),
  })

  const choose = () => input.current?.click()

  const onPick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = '' // picking the same file again still fires a change
    if (!file) return
    upload.reset()
    setPrepareError(null)
    setPreparing(true)
    try {
      setBlob(await resizePhoto(file))
    } catch (err) {
      setBlob(null)
      setPrepareError(err instanceof Error ? err.message : "Couldn't read that photo.")
    } finally {
      setPreparing(false)
    }
  }

  const percent = Math.round(progress * 100)
  const busy = preparing || upload.isPending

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
      {picked ? (
        <img
          src={picked.url}
          alt="What you took, ready to send"
          className="w-full rounded-base border-3 border-border object-contain"
        />
      ) : (
        <button
          type="button"
          onClick={choose}
          disabled={busy}
          className="flex aspect-4/3 w-full flex-col items-center justify-center gap-3 rounded-base border-3 border-dashed border-border p-4 text-center"
        >
          <Camera aria-hidden="true" className="size-16" />
          <span className="font-heading">
            {preparing ? 'Getting your photo ready…' : 'Tap to take a photo'}
          </span>
        </button>
      )}

      {upload.isPending && (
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
      {upload.error && <p role="alert">{upload.error.message}</p>}

      {picked ? (
        <>
          <Button variant="neutral" className="w-full" disabled={busy} onClick={choose}>
            <RotateCcw aria-hidden="true" /> Retake
          </Button>
          <p className="text-sm">
            Your team gets one photo. Check it before you send it.
          </p>
        </>
      ) : (
        <p className="text-sm">Your team gets one photo.</p>
      )}

      <StickyBar aboveTabs>
        {picked ? (
          <Button
            size="xl"
            className="w-full"
            disabled={busy}
            onClick={() => upload.mutate(picked.blob)}
          >
            {upload.isPending
              ? `Uploading… ${percent}%`
              : upload.isError
                ? 'Try again'
                : 'Send photo'}
          </Button>
        ) : (
          <Button size="xl" className="w-full" disabled={busy} onClick={choose}>
            <Camera aria-hidden="true" /> Take photo
          </Button>
        )}
      </StickyBar>
    </div>
  )
}
