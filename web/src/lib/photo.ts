/** Phone photos are shrunk before upload: long edge at most this many pixels. */
export const MAX_EDGE = 1600
export const JPEG_QUALITY = 0.7

/** The size that fits within `max` on its long edge, keeping the aspect ratio. Never upscales. */
export function fitWithin(width: number, height: number, max = MAX_EDGE) {
  const scale = Math.min(1, max / Math.max(width, height))
  return { width: Math.round(width * scale), height: Math.round(height * scale) }
}

/**
 * Decode, shrink and re-encode a photo as JPEG. Re-encoding also drops EXIF (like GPS); the
 * browser applies the EXIF orientation while decoding, so the result is upright.
 */
export async function resizePhoto(file: Blob): Promise<Blob> {
  let bitmap: ImageBitmap
  try {
    bitmap = await createImageBitmap(file)
  } catch {
    throw new Error("Couldn't read that photo. Try taking it again.")
  }
  try {
    const { width, height } = fitWithin(bitmap.width, bitmap.height)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error("Couldn't prepare that photo.")
    ctx.drawImage(bitmap, 0, 0, width, height)
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (blob) =>
          blob ? resolve(blob) : reject(new Error("Couldn't prepare that photo.")),
        'image/jpeg',
        JPEG_QUALITY,
      ),
    )
  } finally {
    bitmap.close()
  }
}
