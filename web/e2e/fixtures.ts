import { type ChildProcess, spawn } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import {
  type APIRequestContext,
  type BrowserContext,
  type Page,
  test as base,
  expect,
} from '@playwright/test'

const WEB_DIR = path.resolve(import.meta.dirname, '..')
const BACKEND_DIR = path.resolve(WEB_DIR, '../backend')
export const ADMIN_KEY = 'e2e-admin-key'

/** The app as deployed: uvicorn serving the API and the built web app from one port. */
export type Server = {
  url: string
  /** SIGTERM, like a Railway deploy; the data dir survives for `start()`. */
  stop(): Promise<void>
  start(): Promise<void>
  /** Stop for good and delete the data dir. */
  dispose(): Promise<void>
  /** Server output with a traceback in it since the last call, i.e. an unhandled error. */
  takeErrors(): string | null
}

export type Team = { id: string; name: string }
export type Game = { id: string; adminToken: string; joinCode: string; teams: Team[] }

type Fixtures = {
  game: Game
  /** Another phone: its own context (storage, network), same device as the project. */
  newPhone: () => Promise<Page>
}

export const test = base.extend<Fixtures, { server: Server }>({
  server: [
    // eslint-disable-next-line no-empty-pattern -- Playwright needs the destructuring
    async ({}, use, workerInfo) => {
      // A fixed port per worker, never a "free" one: while one worker's server restarts, its
      // port is free, and another worker must not take it.
      const server = await startServer(
        Number(process.env.E2E_PORT_BASE) + workerInfo.parallelIndex,
      )
      await use(server)
      await server.dispose()
    },
    { scope: 'worker' },
  ],

  baseURL: async ({ server }, use) => {
    server.takeErrors()
    await use(server.url)
    await server.start() // a test that stopped the server leaves it running for the next
    // A test passes only if the server stayed healthy: no unhandled errors behind the UI.
    expect(server.takeErrors(), 'the server logged an unhandled error').toBeNull()
  },

  game: async ({ request, server }, use) => {
    const created = await request.post(`${server.url}/api/games`, {
      data: { title: 'E2E game' },
      // The server's key skips the per-network limit on new games: every test makes one.
      headers: { 'X-Admin-Token': ADMIN_KEY },
    })
    expect(created.ok()).toBe(true)
    const { game_id: id, admin_token: adminToken } = (await created.json()) as {
      game_id: string
      admin_token: string
    }
    const teams: Team[] = []
    for (const name of ['Red', 'Blue', 'Green']) {
      const res = await request.post(`${server.url}/api/games/${id}/teams`, {
        data: { name },
        headers: { 'X-Admin-Token': adminToken },
      })
      expect(res.ok()).toBe(true)
      teams.push((await res.json()) as Team)
    }
    const admin = await request.get(`${server.url}/api/games/${id}/admin`, {
      headers: { 'X-Admin-Token': adminToken },
    })
    const { join_code: joinCode } = (await admin.json()) as { join_code: string }
    await use({ id, adminToken, joinCode, teams })
  },

  newPhone: async (
    { browser, baseURL, viewport, userAgent, deviceScaleFactor, isMobile, hasTouch },
    use,
  ) => {
    const contexts: BrowserContext[] = []
    await use(async () => {
      const context = await browser.newContext({
        baseURL,
        viewport,
        userAgent,
        deviceScaleFactor,
        isMobile,
        hasTouch,
      })
      contexts.push(context)
      return context.newPage()
    })
    await Promise.all(contexts.map((c) => c.close()))
  },
})

export { expect }

/** Join the game from its link with a name, as a player would. Ends on the team picker. */
export async function joinGame(page: Page, game: Game, name: string) {
  await page.goto(`/join/${game.joinCode}`)
  await page.getByLabel('Your name').fill(name)
  await page.getByRole('button', { name: 'Join', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Pick a team' })).toBeVisible()
}

/** Join the game and pick `team`, as a player would. Ends on the game's Play screen. */
export async function joinTeam(page: Page, game: Game, team: Team, name: string) {
  await joinGame(page, game, name)
  await page.getByRole('button', { name: new RegExp(`^${team.name}`) }).click()
  await page.getByRole('button', { name: `Join ${team.name}` }).click()
  await expect(page).toHaveURL(/\/g\/[^/]+$/)
}

/** A player joined through the API (quick), in `team`. Returns their token. */
export async function apiPlayer(
  request: APIRequestContext,
  server: Server,
  game: Game,
  team: Team,
  name: string,
) {
  const joined = await request.post(`${server.url}/api/join/${game.joinCode}`, {
    data: { name },
  })
  expect(joined.ok()).toBe(true)
  const { token } = (await joined.json()) as { token: string }
  const picked = await request.put(`${server.url}/api/me/team`, {
    data: { team_id: team.id },
    headers: { Authorization: `Bearer ${token}` },
  })
  expect(picked.ok()).toBe(true)
  return token
}

/** Start the game's next round, as the host would (through the API, so it's quick). */
export async function startRound(request: APIRequestContext, server: Server, game: Game) {
  const res = await request.post(`${server.url}/api/games/${game.id}/rounds/next`, {
    headers: { 'X-Admin-Token': game.adminToken },
  })
  expect(res.ok()).toBe(true)
}

/** Open the host screen with the game's admin link. */
export async function openHost(page: Page, game: Game) {
  await page.goto(`/g/${game.id}/admin#token=${game.adminToken}`)
  await expect(page.getByRole('heading', { name: 'Clock' })).toBeVisible()
}

async function startServer(port: number): Promise<Server> {
  const url = `http://127.0.0.1:${port}`
  const dataDir = mkdtempSync(path.join(tmpdir(), 'skorbord-e2e-'))
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    DATA_DIR: dataDir,
    STATIC_DIR: path.join(WEB_DIR, 'dist'),
    ADMIN_KEY,
  }
  // Never call the real LLM judge: without a key, unsure answers go to the host.
  delete env.OPENROUTER_API_KEY
  let proc: ChildProcess | null = null
  let output = ''
  let checked = 0

  const start = async () => {
    if (proc) return
    // Its own process group, so stopping it also stops uvicorn under `uv run`.
    proc = spawn(
      'uv',
      [
        'run',
        '--quiet',
        'uvicorn',
        'skorbord.app:app',
        '--host',
        '127.0.0.1',
        '--port',
        `${port}`,
      ],
      { cwd: BACKEND_DIR, env, detached: true, stdio: ['ignore', 'ignore', 'pipe'] },
    )
    const from = output.length
    const log = () => output.slice(from)
    proc.stderr?.on('data', (chunk: Buffer) => (output += chunk.toString()))
    const deadline = Date.now() + 30_000
    for (;;) {
      if (proc.exitCode !== null) throw new Error(`server exited:\n${log()}`)
      try {
        if ((await fetch(`${url}/api/health`)).ok) return
      } catch {
        // not listening yet
      }
      if (Date.now() > deadline) throw new Error(`server didn't start:\n${log()}`)
      await new Promise((r) => setTimeout(r, 100))
    }
  }

  const stop = async () => {
    const running = proc
    if (!running?.pid) return
    proc = null
    const exited = new Promise((r) => running.once('exit', r))
    process.kill(-running.pid, 'SIGTERM')
    const timer = setTimeout(() => process.kill(-running.pid!, 'SIGKILL'), 10_000)
    await exited
    clearTimeout(timer)
  }

  const takeErrors = () => {
    const recent = output.slice(checked)
    checked = output.length
    return recent.includes('Traceback (most recent call last)') ? recent : null
  }

  await start()
  return {
    url,
    start,
    stop,
    takeErrors,
    dispose: async () => {
      await stop()
      rmSync(dataDir, { recursive: true, force: true })
    },
  }
}
