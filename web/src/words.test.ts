import { expect, test } from 'vitest'
import { firstSentence } from './words'

test('an agent is told in its first sentence', () => {
  expect(firstSentence('The new build works. I will push it.')).toBe('The new build works.')
  expect(firstSentence('Released v0.15.0 of the app today. Next is the demo.')).toBe(
    'Released v0.15.0 of the app today.',
  )
  expect(firstSentence('Yes. The rows are fixed now. More later.')).toBe('Yes. The rows are fixed now.')
  expect(firstSentence('Fix the seat map')).toBe('Fix the seat map')
  expect(firstSentence('')).toBe('')
})
