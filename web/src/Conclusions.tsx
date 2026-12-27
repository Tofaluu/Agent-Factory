import type { ReactNode } from 'react'
import { useData } from './data'
import type { Conclusion } from './types'
import { plural, span } from './words'

const some = (names: string[]) =>
  names.slice(0, 2).join(', ') + (names.length > 2 ? ` and ${names.length - 2} more` : '')

/** What was measured, and what could be done about it. */
function told(c: Conclusion): { what: ReactNode; next: string } {
  switch (c.kind) {
    case 'again':
      return {
        what: (
          <>
            <a href={'#/t/' + c.id}>{c.id}</a> took {span(c.seconds)} more after its first review
          </>
        ),
        next: c.topic
          ? `${plural(c.reviews, 'review')}, and “${c.topic}” came back in ${c.came_back}. Make it a rule in the ticket.`
          : `${plural(c.reviews, 'review')}. Split the ticket, or say what done means.`,
      }
    case 'slow':
      return {
        what: (
          <>
            {some(c.names)} ran for {span(c.seconds)}
          </>
        ),
        next:
          `${plural(c.times, 'time')}` +
          (c.failed ? `, and ${c.failed} failed. ` : '. ') +
          'Run only the part that changed.',
      }
    case 'failing':
      return {
        what: (
          <>
            {some(c.names)} failed {c.failed} of {plural(c.known, 'time')}
          </>
        ),
        next: `Those runs took ${span(c.seconds)}. Fix it, or tell agents how to run it.`,
      }
  }
}

interface Line {
  key: string
  what: ReactNode
  next: string
}

export function List({ of }: { of: (Line | undefined)[] }) {
  const lines = of.filter((line) => !!line)
  if (!lines.length) return null
  return (
    <ol className="conclusions">
      {lines.map(({ key, what, next }) => (
        <li key={key}>
          <h2>{what}</h2>
          <p>{next}</p>
        </li>
      ))}
    </ol>
  )
}

/** The most expensive problems, on top of the Bottlenecks page. */
export function Conclusions({ days }: { days: number }) {
  const { data } = useData<Conclusion[]>('/api/conclusions?days=' + days)
  return <List of={(data ?? []).map((c) => ({ key: c.kind, ...told(c) }))} />
}

/** Only the first, on the Live page. */
export function Biggest() {
  const { data } = useData<Conclusion[]>('/api/conclusions?days=7', 60000)
  if (!data?.[0]) return null
  return (
    <p className="biggest">
      <span className="quiet">Biggest bottleneck this week:</span> {told(data[0]).what}.{' '}
      <a href="#/time">All bottlenecks</a>
    </p>
  )
}
