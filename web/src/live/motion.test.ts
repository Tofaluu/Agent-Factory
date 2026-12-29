import { expect, test } from 'vitest'
import type { Lane } from '../types'
import { atWork, changes } from './motion'

const crew = (...now: [string, string | null][]) =>
  atWork(now.map(([id, kind]) => ({ id, now: kind && [kind, '', 0] }) as unknown as Lane))
const between = (a: ReturnType<typeof crew>, b: ReturnType<typeof crew>) => {
  const { turned, moved } = changes(a, b)
  return { turned: [...turned], moved }
}

test('a new step of an agent at work is no news', () => {
  expect(between(crew(['a', 'think']), crew(['a', 'run']))).toEqual({ turned: [], moved: false })
})

test('starting, finishing and asking for permission are news', () => {
  const before = crew(['a', 'run'], ['b', null], ['c', 'write'])
  expect(between(before, crew(['a', null], ['b', 'think'], ['c', 'you']))).toEqual({
    turned: ['a', 'b', 'c'],
    moved: false,
  })
})

test('rows move when an agent joins, leaves or replaces another', () => {
  const before = crew(['a', 'run'], ['b', null])
  expect(between(before, crew(['a', 'run']))).toEqual({ turned: [], moved: true })
  expect(between(before, crew(['a', 'run'], ['c', null]))).toEqual({ turned: [], moved: true })
  expect(between(before, crew(['a', 'run'], ['b', null], ['c', 'run']))).toEqual({
    turned: ['c'],
    moved: true,
  })
})
