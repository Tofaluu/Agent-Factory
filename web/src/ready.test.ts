import { expect, test } from 'vitest'
import { needs } from './ready'

test('a page asks for its own data', () => {
  expect(needs('/t/F-036')).toEqual(['/api/tickets/F-036'])
  expect(needs('/s/claude:a%2Fb')).toEqual(['/api/session?id=claude%3Aa%2Fb'])
  expect(needs('/command/npm%20test')).toEqual(['/api/command?name=npm%20test&days=7'])
  expect(needs('/')).toContain('/api/now')
  expect(needs('/find/lamps')).toEqual(['/api/names'])
  expect(needs('/nowhere')).toEqual([])
})
