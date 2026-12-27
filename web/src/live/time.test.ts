import { expect, test } from 'vitest'
import type { Lane } from '../types'
import { blocks, repeats, share, ticks, together, working } from './time'

const lane = (more: Partial<Lane>): Lane => ({
  id: 'a',
  name: 'A',
  tool: 'codex',
  lead: false,
  group: 'a',
  ticket: null,
  folder: null,
  about: null,
  goal: null,
  step: null,
  note: null,
  last: null,
  round: null,
  trouble: null,
  jobs: 1,
  acts: [],
  runs: [],
  spent: [],
  now: null,
  since: null,
  turn: null,
  task: null,
  talk: null,
  ...more,
})

test('time is added up by kind, up to the moment shown', () => {
  const one = lane({
    acts: [
      [0, 100, 'think', ''],
      [100, 400, 'run', 'a.py'],
    ],
  })
  expect(share([one], 400)).toEqual([
    ['run', 300],
    ['think', 100],
  ])
  expect(share([one], 150)).toEqual([
    ['think', 100],
    ['run', 50],
  ])
})

test('repeats are ordered by time, and a command with several scripts counts once', () => {
  const one = lane({
    runs: [
      [0, 5, ['push'], false],
      [10, 5, ['push'], false],
      [20, 5, ['push'], null],
      [30, 90, ['a.py', 'b.py'], true],
      [150, 90, ['a.py', 'b.py'], false],
      [300, 900, ['once.py'], false],
    ],
  })
  expect(repeats([one], 9999)).toEqual([
    { name: 'a.py', times: 2, seconds: 180, failed: 1 },
    { name: 'push', times: 3, seconds: 15, failed: 0 },
  ])
})

test('blocks cover the time that was worked and join what belongs together', () => {
  const drawn = blocks(
    [
      [0, 1800, 'think', ''],
      [1800, 3600, 'run', 'a.py'],
    ],
    0,
    3600,
  )
  expect(drawn).toEqual([
    [0, 1800, 'think', ''],
    [1800, 3600, 'run', 'a.py'],
  ])
})

test('helpers in one row do not cover the same time twice', () => {
  const row = together([lane({ acts: [[0, 100, 'think', '']] }), lane({ acts: [[50, 150, 'run', 'a.py']] })])
  expect(row.acts).toEqual([
    [0, 100, 'think', ''],
    [100, 150, 'run', 'a.py'],
  ])
})

test('who waits for helpers or for a person is not working', () => {
  expect(working(lane({ now: ['run', 'a.py'] }), 0, true)).toBe(true)
  expect(working(lane({ now: ['helpers', ''] }), 0, true)).toBe(false)
  expect(working(lane({ now: ['yours', ''] }), 0, true)).toBe(false)
  expect(working(lane({ acts: [[0, 10, 'write', '']] }), 5, false)).toBe(true)
})

test('at most seven marks', () => {
  for (const hours of [1, 2, 4, 12, 24]) {
    const marks = ticks(0, hours * 3600)
    expect(marks.length).toBeGreaterThan(1)
    expect(marks.length).toBeLessThanOrEqual(7)
  }
})
