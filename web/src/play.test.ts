import { expect, test } from 'vitest'
import { LENGTH, play } from './play'
import type { Floor, Lane } from './types'

const lane = (id: string, group: string, now: Lane['now']) =>
  ({
    id,
    group,
    now,
    lead: id === group,
    acts: [[900, 1000, 'run', 'check.py']],
    trouble: id === 'crew4' ? { kind: 'failing', name: 'test_seat_map.py', times: 5 } : null,
    talk: { asked: null, said: null, steps: [] },
  }) as unknown as Lane
const at = (seconds: number) =>
  play(
    {
      start: 0,
      end: 1000 + seconds,
      now: true,
      lanes: [
        lane('claude:chat', 'claude:chat', ['run', 'check.py']),
        lane('crew', 'crew', ['run', 'check.py']),
        lane('crew4', 'crew', ['run', 'test_seat_map.py']),
        lane('crew5', 'crew', ['run', 'check.py']),
      ],
    } as unknown as Floor,
    1000,
    seconds,
  ).lanes
const one = (seconds: number, id: string) => at(seconds).find((l) => l.id === id)

test('it begins as the answers were taken', () => {
  expect(one(0, 'crew4')?.trouble?.times).toBe(5)
  expect(at(0)).toHaveLength(4)
})
test('the stuck helper recovers and ends', () => {
  expect(one(21, 'crew4')?.trouble).toBeNull()
  expect(one(45, 'crew4')?.now).toBeNull()
})
test('Claude asks, and goes on after the answer', () => {
  expect(one(35, 'claude:chat')?.now?.[0]).toBe('you')
  expect(one(52, 'claude:chat')?.talk?.asked?.text).toBe('beside it')
  expect(one(52, 'claude:chat')?.talk?.asked?.to).toMatch(/\?$/)
})
test('a reviewer joins the helpers of Codex', () => {
  expect(one(39, 'review')).toBeUndefined()
  expect(at(45).at(-1)?.id).toBe('review')
})
test('what they did never overlaps or lies ahead', () => {
  for (let s = 0; s < LENGTH; s++)
    for (const { acts } of at(s))
      acts.forEach(([from, to], i) => {
        expect(to).toBeGreaterThanOrEqual(from)
        expect(to).toBeLessThanOrEqual(1000 + s)
        if (i) expect(from).toBeGreaterThanOrEqual(acts[i - 1]![1])
      })
})
