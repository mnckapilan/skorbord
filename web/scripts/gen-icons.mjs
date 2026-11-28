import sharp from 'sharp'
const out = new URL('../public/', import.meta.url).pathname
const svg = (inset) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" fill="#ffdc58"/><g transform="translate(256 256) scale(${inset}) translate(-256 -256)"><rect x="124" y="124" width="280" height="280" fill="#000"/><rect x="108" y="108" width="280" height="280" fill="#fff" stroke="#000" stroke-width="24"/><path d="M160 320l64-80 52 44 64-96" fill="none" stroke="#000" stroke-width="30" stroke-linecap="square"/></g></svg>`
const jobs = [
  ['pwa-192x192.png', 192, 1],
  ['pwa-512x512.png', 512, 1],
  ['maskable-192x192.png', 192, 0.7],
  ['maskable-512x512.png', 512, 0.7],
  ['apple-touch-icon.png', 180, 0.85],
]
for (const [n, s, i] of jobs)
  await sharp(Buffer.from(svg(i)))
    .resize(s, s)
    .png()
    .toFile(out + n)
