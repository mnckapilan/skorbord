import { expect, joinTeam, test } from './fixtures'

test('a player joins from the invite link and waits in the lobby', async ({
  page,
  game,
}) => {
  await joinTeam(page, game.teams[0]!, 'Ada')
  await expect(page.getByRole('heading', { name: 'E2E game' })).toBeVisible()
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()
})

test('a returning player is recognised on the same phone', async ({ page, game }) => {
  await joinTeam(page, game.teams[0]!, 'Ada')
  await page.goto(`/join/${game.teams[0]!.invite_code}`)
  await expect(
    page.getByText('You already joined this game on this phone.'),
  ).toBeVisible()
})
