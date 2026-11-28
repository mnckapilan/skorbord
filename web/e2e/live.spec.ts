import { expect, joinTeam, openHost, test } from './fixtures'

// Live updates end to end: the host acts on one phone, players see it on theirs without a
// reload, and a phone that drops off the network (or a server that restarts) catches up.

test('players see the host start a round without reloading', async ({
  page,
  game,
  newPhone,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()

  const host = await newPhone()
  await openHost(host, game)
  await host.getByRole('button', { name: /^Start / }).click()

  await expect(page.getByRole('timer').first()).toBeVisible()
  await expect(page.getByText('Waiting for the host to start')).toBeHidden()
})

test('a phone that goes offline says so and catches up when back', async ({
  page,
  context,
  game,
  newPhone,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()

  await context.setOffline(true)
  await expect(page.getByText("You're offline")).toBeVisible()

  // The round starts while this phone can't hear about it.
  const host = await newPhone()
  await openHost(host, game)
  await host.getByRole('button', { name: /^Start / }).click()
  await expect(host.getByRole('button', { name: 'End round now' })).toBeVisible()
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()

  await context.setOffline(false)
  await expect(page.getByText("You're offline")).toBeHidden()
  await expect(page.getByRole('timer').first()).toBeVisible()
})

test('players ride out a server restart, like a deploy', async ({
  page,
  game,
  server,
  newPhone,
}) => {
  await joinTeam(page, game, game.teams[0]!, 'Ada')
  await expect(page.getByText('Waiting for the host to start')).toBeVisible()

  await server.stop()
  await expect(page.getByText('Reconnecting')).toBeVisible()

  await server.start()
  await expect(page.getByText('Reconnecting')).toBeHidden({ timeout: 20_000 })

  // The new connection carries live updates again.
  const host = await newPhone()
  await openHost(host, game)
  await host.getByRole('button', { name: /^Start / }).click()
  await expect(page.getByRole('timer').first()).toBeVisible()
})
