import { afterEach, expect, it, vi } from 'vitest'
import { JPEG_QUALITY, fitWithin, resizePhoto } from './photo'

afterEach(() => vi.restoreAllMocks())

it('fits the long edge within the limit, keeping the aspect ratio', () => {
  expect(fitWithin(4032, 3024)).toEqual({ width: 1600, height: 1200 })
  expect(fitWithin(3024, 4032)).toEqual({ width: 1200, height: 1600 })
  expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 }) // never upscales
  expect(fitWithin(1000, 333, 500)).toEqual({ width: 500, height: 167 })
})

const bitmap = (width: number, height: number) => ({ width, height, close: vi.fn() })

it('shrinks and re-encodes as JPEG', async () => {
  const bmp = bitmap(4000, 3000)
  vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue(bmp))
  const drawImage = vi.fn()
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    drawImage,
  } as unknown as CanvasRenderingContext2D)
  const out = new Blob(['jpeg'])
  const toBlob = vi
    .spyOn(HTMLCanvasElement.prototype, 'toBlob')
    .mockImplementation(function (this: HTMLCanvasElement, cb) {
      expect([this.width, this.height]).toEqual([1600, 1200])
      cb(out)
    })
  await expect(resizePhoto(new Blob(['raw']))).resolves.toBe(out)
  expect(drawImage).toHaveBeenCalledWith(bmp, 0, 0, 1600, 1200)
  expect(toBlob).toHaveBeenCalledWith(expect.any(Function), 'image/jpeg', JPEG_QUALITY)
  expect(bmp.close).toHaveBeenCalled()
})

it('fails clearly when the photo cannot be decoded', async () => {
  vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValue(new Error('decode')))
  await expect(resizePhoto(new Blob(['raw']))).rejects.toThrow(
    "Couldn't read that photo.",
  )
})

it('fails clearly without a canvas', async () => {
  const bmp = bitmap(10, 10)
  vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue(bmp))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  await expect(resizePhoto(new Blob(['raw']))).rejects.toThrow(
    "Couldn't prepare that photo.",
  )
  expect(bmp.close).toHaveBeenCalled()
})

it('fails clearly when encoding gives nothing', async () => {
  vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue(bitmap(10, 10)))
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
    drawImage: vi.fn(),
  } as unknown as CanvasRenderingContext2D)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => cb(null))
  await expect(resizePhoto(new Blob(['raw']))).rejects.toThrow(
    "Couldn't prepare that photo.",
  )
})
