import { expect, it } from 'vitest'
import { inviteCode } from './invite'

it('reads the code from a bare code or a join link', () => {
  expect(inviteCode('  abc_12 ')).toBe('abc_12')
  expect(inviteCode('https://skorbord.app/join/Xk3-p9?utm=1')).toBe('Xk3-p9')
  expect(inviteCode('/join/a%20b#top')).toBe('a b')
  expect(inviteCode('')).toBe('')
})
