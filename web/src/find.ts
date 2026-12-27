import type { Names, Ticket } from './types'
import { called } from './words'

const MOST = 8

/** Every word must be in the text, in any order. */
export function find(asked: string, names: Names, tickets: Ticket[]) {
  const words = asked.toLowerCase().split(/\s+/).filter(Boolean)
  const among = <T>(all: T[], text: (one: T) => string) => {
    const hits = words.length
      ? all.filter((one) => {
          const said = text(one).toLowerCase()
          return words.every((word) => said.includes(word))
        })
      : []
    return { of: hits.length, shown: hits.slice(0, MOST) }
  }
  return {
    tickets: among(tickets, (t) => `${t.id} ${t.title}`),
    sessions: among(names.sessions, (s) => `${called(s)} ${s.agent} ${s.ticket_id ?? ''} ${s.folder ?? ''}`),
    files: among(names.files, (f) => f.name),
    commands: among(names.commands, (c) => c.name),
    problems: among(names.problems, (p) => `${p.topic ?? ''} ${p.summary}`),
  }
}

const LONG = 180

/** The part of a long text in which the first of the words stands. */
export function near(text: string, asked: string) {
  if (text.length <= LONG) return text
  const word = asked.toLowerCase().split(/\s+/).filter(Boolean)[0] ?? '',
    at = Math.max(0, text.toLowerCase().indexOf(word)),
    from = at < LONG - 40 ? 0 : text.lastIndexOf(' ', at - 60) + 1,
    to = text.lastIndexOf(' ', from + LONG)
  return (from ? '… ' : '') + text.slice(from, to > from ? to : from + LONG).replaceAll('`', '') + ' …'
}
