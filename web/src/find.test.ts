import { expect, test } from 'vitest'
import { find, near } from './find'
import type { Names, Ticket } from './types'

const names = {
  sessions: [
    {
      id: 'a',
      tool: 'codex',
      agent: 'lamp_review',
      goal: null,
      ticket_id: 'C-1',
      folder: null,
      started_at: '',
    },
    {
      id: 'b',
      tool: 'claude',
      agent: 'claude',
      goal: 'New lamps',
      ticket_id: null,
      folder: 'shop',
      started_at: '',
    },
  ],
  files: [{ name: 'lamp.py', times: 2, last: '', tickets: [] }],
  problems: [{ id: 'p', summary: 'The bulb stays on.', topic: 'lamp', ticket_id: 'C-1', day: null }],
  commands: [],
} as unknown as Names
const tickets = [{ id: 'C-1', title: 'Lamps glow' }] as Ticket[]

test('every word must be there, in any order and case', () => {
  const got = find('REVIEW lamp', names, tickets)
  expect(got.sessions.shown.map((s) => s.id)).toEqual(['a'])
  expect(got.tickets.of).toBe(0)
  expect(find('lamp', names, tickets).sessions.of).toBe(2)
  expect(find('lamp bulb', names, tickets).problems.of).toBe(1)
  expect(find('  ', names, tickets).files.of).toBe(0)
})

test('a long text is cut around the word', () => {
  const text = 'word '.repeat(80) + 'needle ' + 'word '.repeat(80)
  expect(near(text, 'Needle')).toContain('needle')
  expect(near(text, 'needle').length).toBeLessThan(200)
  expect(near('short', 'x')).toBe('short')
})
