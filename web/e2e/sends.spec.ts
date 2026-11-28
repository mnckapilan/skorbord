import sharp from 'sharp'
import { type Page } from '@playwright/test'
import { expect, joinTeam, startRound, test } from './fixtures'

// Sending answers on patchy store Wi-Fi: a send waits while the phone is offline, fails
// plainly when the network does, gives up instead of hanging, and warns when time runs out.

const STORE = 'warmup-store' // text quiz, answer "Croydon" (an exact match: no LLM)
const LOGO = 'warmup-logo' // one photo

// These tests fake network failures with page.route, which on WebKit can't see requests that
// pass through a service worker. Ours never touches /api (it only serves the app shell), so
// turning it off here changes nothing they test.
test.use({ serviceWorkers: 'block' })

test.beforeEach(async ({ page, game, request, server }) => {
  await page.clock.install() // real time keeps flowing; tests can jump ahead
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await startRound(request, server, game)
})

async function openChallenge(page: Page, gameId: string, challengeId: string) {
  await page.goto(`/g/${gameId}/c/${challengeId}`)
  await expect(page.getByRole('timer').first()).toBeVisible()
}

test('an answer sent offline waits, then goes by itself', async ({
  page,
  context,
  game,
}) => {
  await openChallenge(page, game.id, STORE)
  await context.setOffline(true)
  await page.getByLabel('Your answer').fill('Croydon')
  await page.getByRole('button', { name: 'Save answer' }).click()

  await expect(
    page.getByRole('button', { name: 'Waiting for connection…' }),
  ).toBeDisabled()
  await expect(page.getByText('Your answer will send by itself')).toBeVisible()

  await context.setOffline(false)
  await expect(page.getByText('Answer saved')).toBeVisible()
  await expect(page.getByText('Your answer will send by itself')).toBeHidden()
})

test('a send that fails says so plainly, and sending again works', async ({
  page,
  game,
}) => {
  await openChallenge(page, game.id, STORE)
  // The phone thinks it's online, but nothing gets through.
  await page.route('**/api/submissions', (route) => route.abort('internetdisconnected'))
  await page.getByLabel('Your answer').fill('Croydon')
  await page.getByRole('button', { name: 'Save answer' }).click()
  await expect(page.getByRole('alert')).toContainText(
    "No connection, so we can't tell whether your answer got through.",
  )

  await page.unroute('**/api/submissions')
  await page.getByRole('button', { name: 'Save answer' }).click()
  await expect(page.getByText('Answer saved')).toBeVisible()
})

test('a send that hangs gives up instead of spinning forever', async ({ page, game }) => {
  await openChallenge(page, game.id, STORE)
  await page.route('**/api/submissions', () => {}) // never answers
  await page.getByLabel('Your answer').fill('Croydon')
  await page.getByRole('button', { name: 'Save answer' }).click()
  await expect(page.getByRole('button', { name: 'Save answer' })).toBeDisabled()

  await page.clock.fastForward(16_000)
  await expect(page.getByRole('alert')).toContainText('The connection is too slow')
  await expect(page.getByRole('button', { name: 'Save answer' })).toBeEnabled()
})

test('a photo upload that stalls gives up and keeps the photo', async ({
  page,
  game,
}) => {
  await openChallenge(page, game.id, LOGO)
  await page.route('**/api/submissions/photo', () => {}) // never answers
  const jpeg = await sharp({
    create: { width: 64, height: 64, channels: 3, background: '#ffdc58' },
  })
    .jpeg()
    .toBuffer()
  await page.getByLabel('Photo', { exact: true }).setInputFiles({
    name: 'logo.jpg',
    mimeType: 'image/jpeg',
    buffer: jpeg,
  })
  await page.getByRole('button', { name: /^Send photo/ }).click()
  await expect(page.getByRole('button', { name: /^Uploading/ })).toBeVisible()

  // Jump past the stall limit (again, if the upload was still trickling in).
  await expect(async () => {
    await page.clock.fastForward(31_000)
    await expect(page.getByRole('alert')).toContainText(
      "too slow, so we can't tell whether your photo got through",
      { timeout: 500 },
    )
  }).toPass()
  await expect(page.getByRole('button', { name: 'Try again' })).toBeEnabled()
})

test('a stuck send warns when time is nearly up', async ({ page, context, game }) => {
  await openChallenge(page, game.id, STORE)
  await context.setOffline(true)
  await page.getByLabel('Your answer').fill('Croydon')
  await page.getByRole('button', { name: 'Save answer' }).click()
  await expect(page.getByText('Your answer will send by itself')).toBeVisible()
  const warning = page.getByRole('alert')
  await expect(warning).toBeHidden() // ten minutes left: no need to worry yet

  await page.clock.fastForward('09:00')
  await expect(warning).toContainText(/Only 1:\d\d left\. Find better signal/)

  await page.clock.fastForward('02:00')
  await expect(warning).toContainText(
    "Time's up. If it hasn't reached us yet, it won't count.",
  )
})
