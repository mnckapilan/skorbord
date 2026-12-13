import { expect, joinGame, joinTeam, openHost, startRound, test } from './fixtures'

test('a player joins with the link, picks a team and waits in the lobby', async ({
  page,
  game,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await expect(page.getByRole('heading', { name: 'E2E game' })).toBeVisible()
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()
})

test('a player types the game code from the home page', async ({ page, game }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Join a game' }).click()
  // Typed in lower case: codes are not case-sensitive.
  await page.getByLabel('Game code').fill(game.joinCode.toLowerCase())
  await page.getByRole('button', { name: 'Find the game' }).click()
  await expect(page.getByText('E2E game')).toBeVisible()
  await page.getByLabel('Your name').fill('Ada')
  await page.getByRole('button', { name: 'Join', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Pick a team' })).toBeVisible()
})

test('a returning player is recognised on the same phone', async ({ page, game }) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await page.goto(`/join/${game.joinCode}`)
  await expect(
    page.getByText('You already joined this game on this phone.'),
  ).toBeVisible()
})

test('players self-organise: one starts a team, a friend sees it live and joins', async ({
  page,
  game,
  newPhone,
}) => {
  await joinGame(page, game, 'Ada')
  const friend = await newPhone()
  await joinGame(friend, game, 'Bo')

  await page.getByRole('button', { name: 'New team' }).click()
  await page.getByLabel('New team name').fill('Meatballs')
  await page.getByRole('button', { name: 'Start Meatballs' }).click()
  await expect(page).toHaveURL(/\/g\/[^/]+$/)

  // Bo's picker gets the new team without a reload, with Ada in it.
  const meatballs = friend.getByRole('button', { name: /^Meatballs/ })
  await expect(meatballs).toContainText('Ada')
  await meatballs.click()
  await friend.getByRole('button', { name: 'Join Meatballs' }).click()
  await expect(friend).toHaveURL(/\/g\/[^/]+$/)

  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Meatballs' })).toBeVisible()
  await expect(page.getByText('Bo', { exact: true })).toBeVisible()
})

test('teams lock during a round, and the host can still move people', async ({
  page,
  game,
  newPhone,
  request,
  server,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await startRound(request, server, game)
  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await expect(page.getByText(/locked while a round is on/)).toBeVisible()

  const host = await newPhone()
  await openHost(host, game)
  await host.getByLabel('Move Ada to').selectOption({ label: 'Blue' })
  await expect(page.getByRole('heading', { level: 1, name: 'Blue' })).toBeVisible()
})

test('home offers to continue a game, and forgets one that was deleted', async ({
  page,
  game,
  request,
  server,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await page.getByRole('link', { name: 'Team', exact: true }).click()
  await page.getByRole('link', { name: 'Play a different game' }).click()
  await expect(page.getByRole('heading', { name: 'E2E game' })).toBeVisible()
  await expect(page.getByText("You're Ada in Red")).toBeVisible()
  await page.getByRole('link', { name: 'Continue' }).click()
  await expect(page).toHaveURL(/\/g\/[^/]+$/)

  const gone = await request.delete(`${server.url}/api/games/${game.id}`, {
    headers: { 'X-Admin-Token': game.adminToken },
  })
  expect(gone.ok()).toBe(true)

  // An old link to it explains itself and leads home, where it's no longer offered.
  await page.goto(`/g/${game.id}/board`)
  await expect(page.getByRole('heading', { name: 'Game not found' })).toBeVisible()
  await page.getByRole('link', { name: 'Go home' }).click()
  await expect(page.getByRole('link', { name: 'Join a game' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Continue' })).toBeHidden()
  await page.reload()
  await expect(page.getByRole('link', { name: 'Join a game' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Continue' })).toBeHidden()
})
