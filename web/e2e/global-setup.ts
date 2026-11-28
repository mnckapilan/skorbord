import { execFileSync } from 'node:child_process'

/** Always test what we'd ship: build the app the server will serve (E2E_SKIP_BUILD=1 skips). */
export default function globalSetup() {
  if (process.env.E2E_SKIP_BUILD) return
  execFileSync('pnpm', ['exec', 'vite', 'build', '--logLevel', 'warn'], {
    cwd: import.meta.dirname + '/..',
    stdio: 'inherit',
  })
}
