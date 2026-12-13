import { apiPlayer, expect, joinTeam, startRound, test } from './fixtures'

// Notifications: when another team scores, every phone hears about it (a live ping, then the
// feed), and the board lists it under Latest.

test('a phone hears when another team scores and takes the lead', async ({
  page,
  request,
  server,
  game,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await startRound(request, server, game)
  await expect(page.getByRole('timer').first()).toBeVisible()

  // Blue answers the warm-up's "Which IKEA are you in?" (challenge 2) on another phone.
  const token = await apiPlayer(request, server, game, game.teams[1]!, 'Bo')
  const sent = await request.post(`${server.url}/api/submissions`, {
    data: { challenge_id: 'warmup-store', answer: 'Croydon' },
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(sent.ok()).toBe(true)

  const toasts = page.locator('[data-slot=toast-title]')
  await expect(toasts.filter({ hasText: 'Blue got #2 right' })).toBeVisible()
  await expect(toasts.filter({ hasText: 'Blue takes the lead' })).toBeVisible()

  await page.getByRole('link', { name: 'Board', exact: true }).click()
  const latest = page.getByRole('region', { name: 'Latest' })
  await expect(latest.getByText('Blue got #2 right')).toBeVisible()
  await expect(latest.getByText('+10 pts')).toBeVisible()
})
