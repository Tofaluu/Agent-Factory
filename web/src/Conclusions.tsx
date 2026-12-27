import type { ReactNode } from 'react'
import { useData } from './data'
import type { Command, Conclusion } from './types'
import { commandName, commandPage, isFile, plural, shortTopic, span, toolWords } from './words'

const which = (c: Command) => <a href={commandPage(c.name)}>{commandName(c)}</a>
const isCheck = (name: string) => /test|check|lint|build|verify|clippy|vet|tsc|ruff/i.test(name)

/** What helps against an error that says by its name what is wrong. */
function remedy(error: string, who: string) {
  if (/Permission|AccessDenied/i.test(error)) return `Give ${who} access to that folder.`
  if (/ModuleNotFound|ImportError/i.test(error)) return `Install what is missing where ${who} works.`
  if (/Timeout/i.test(error)) return 'Give it more time, or make it faster.'
  return 'Open it to see the error.'
}

/** The error behind most of the lost time, and what helps against it. */
function why({ error, failed, by }: Extract<Conclusion, { kind: 'failing' }>) {
  if (!error?.name) return `${error?.times ?? failed} of them gave no reason. Let it print one.`
  const one = by?.name && 2 * by.failed > failed ? by : null
  const who = !one ? 'the agents' : one.name === one.tool ? toolWords[one.tool] : one.name!
  return `${error.times} of them: ${error.name}. ${remedy(error.name, who)}`
}

/** What was measured, and what could be done about it. */
function told(c: Conclusion): { what: ReactNode; next: string } {
  switch (c.kind) {
    case 'again':
      return {
        what: (
          <>
            <a href={'#/t/' + c.id}>{c.id}</a> took {span(c.in_all)} more after its first review
          </>
        ),
        next: c.topic
          ? `${plural(c.reviews, 'review')}, and “${shortTopic(c.topic)}” came back in ${c.came_back}. ${isFile(c.topic) ? 'Tell agents what goes wrong in this file.' : 'Make it a rule in the ticket.'}`
          : `${plural(c.reviews, 'review')}. Split the ticket, or say what done means.`,
      }
    case 'slow':
      return {
        what: (
          <>
            {which(c)} kept agents waiting for {span(c.seconds)}
          </>
        ),
        next:
          `${plural(c.times, 'time')}` +
          (c.failed ? `, and ${c.failed} failed. ` : '. ') +
          (c.purpose && 4 * c.purpose.seconds >= c.seconds
            ? `Longest: “${c.purpose.name}”, ${span(c.purpose.seconds)}. `
            : c.ticket && 4 * c.ticket.seconds >= c.seconds
              ? `${c.ticket.name} alone took ${span(c.ticket.seconds)}. `
              : '') +
          (c.loop ? `${c.loop} of them also waited in a loop. ` : '') +
          (c.chain
            ? (c.alone ? `Alone, ${c.script} takes ${span(c.alone)}. ` : '') +
              'Run the parts one by one to see which is slow.'
            : c.again > 1 && 10 * c.again_seconds >= c.seconds
              ? `${plural(c.again, 'run')} came without an edit since the last one.`
              : isCheck(c.name)
                ? 'Run only the part that changed.'
                : 'Make it faster, or run it less often.'),
      }
    case 'failing':
      return {
        what: (
          <>
            {which(c)} failed {plural(c.failed, 'time')}
          </>
        ),
        next: `Of ${c.known} with a known result. Those took ${span(c.seconds)}. ${why(c)}`,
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
