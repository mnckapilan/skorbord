import { defineConfig, devices } from '@playwright/test'

/**
 * Browser tests against the production topology: a fresh `vite build` served by uvicorn, like
 * Railway. Each worker starts its own server and data dir (`e2e/fixtures.ts`), so tests can
 * stop and restart it to play a deploy. Phones only: Chromium for Android, WebKit for iPhone.
 */
// Worker N's server listens on E2E_PORT_BASE + N. Picked once here; workers inherit it.
process.env.E2E_PORT_BASE ??= String(20_000 + Math.floor(Math.random() * 20_000))

export default defineConfig({
  testDir: 'e2e',
  globalSetup: './e2e/global-setup.ts',
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : [['list']],
  expect: { timeout: 10_000 },
  use: {
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'android', use: { ...devices['Pixel 7'] } },
    { name: 'iphone', use: { ...devices['iPhone 15'] } },
  ],
})
