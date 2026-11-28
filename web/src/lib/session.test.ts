import { beforeEach, expect, it } from 'vitest'
import {
  adminGameIds,
  clearSession,
  getAdminToken,
  getSession,
  setAdminToken,
  setSession,
} from './session'

const session = { token: 'tok', gameId: 'g1', playerId: 'p1', teamId: 't1' }

beforeEach(() => localStorage.clear())

it('round-trips and clears the player session', () => {
  expect(getSession()).toBeNull()
  setSession(session)
  expect(getSession()).toEqual(session)
  expect(localStorage.getItem('skorbord.session')).toBe(JSON.stringify(session))
  clearSession()
  expect(getSession()).toBeNull()
})

it('ignores corrupt or incomplete stored sessions', () => {
  localStorage.setItem('skorbord.session', '{nope')
  expect(getSession()).toBeNull()
  localStorage.setItem('skorbord.session', JSON.stringify({ token: 'x' }))
  expect(getSession()).toBeNull()
})

it('keeps admin tokens per game', () => {
  expect(getAdminToken('g1')).toBeNull()
  setAdminToken('g1', 'a')
  setAdminToken('g2', 'b')
  expect(getAdminToken('g1')).toBe('a')
  expect(getAdminToken('g2')).toBe('b')
  expect(adminGameIds()).toEqual(['g1', 'g2'])
  expect(JSON.parse(localStorage.getItem('skorbord.admin')!)).toEqual({
    g1: 'a',
    g2: 'b',
  })
})

it('survives a malformed admin map', () => {
  localStorage.setItem('skorbord.admin', '[1]')
  expect(adminGameIds()).toEqual([])
})
