import { useState } from 'react'
import { put } from './data'
import type { Away, Ticket } from './types'
import { clock, compact, shortDay } from './words'

const FEW = 6,
  lines = [
    ['waiting', 'Waiting for you'],
    ['merged', 'Merged'],
    ['sent_back', 'Sent back'],
    ['started', 'Started'],
  ] as const
const midnight = (at: number) => new Date(at).setHours(0, 0, 0, 0)
function since(seconds: number) {
  const at = seconds * 1000,
    days = Math.round((midnight(Date.now()) - midnight(at)) / 864e5)
  return `Since ${days === 0 ? '' : days === 1 ? 'yesterday ' : days < 7 ? new Date(at).toLocaleDateString(undefined, { weekday: 'long' }) + ' ' : shortDay(new Date(at).toISOString()) + ', '}${clock(seconds)}`
}

/** What happened since the last visit, until the reader has seen it. */
export function AwayNote({ away, tickets, changed }: { away: Away; tickets: Ticket[]; changed: () => void }) {
  const [all, setAll] = useState<string[]>([]),
    [error, setError] = useState(''),
    title = (id: string) => tickets.find((t) => t.id === id)?.title
  const seen = () => put('/api/visit', { seen: true }).then(changed, (e: Error) => setError(e.message))
  return (
    <section className="away" aria-label="Since your last visit">
      <p>
        <b>{since(away.since)}</b>
        {away.tokens > 0 && <span className="quiet">{compact(away.tokens)} new tokens</span>}
        <button type="button" className="plain" onClick={seen}>
          Seen
        </button>
      </p>
      <ul>
        {lines.map(([key, name]) => {
          const ids = away[key],
            shown = all.includes(key) || ids.length <= FEW + 1 ? ids : ids.slice(0, FEW)
          return (
            ids.length > 0 && (
              <li key={key}>
                <span className={key === 'waiting' ? 'is-you' : 'quiet'}>{name}</span>
                <span>
                  {shown.map((id, i) => (
                    <span key={id}>
                      {i > 0 && ', '}
                      <a href={'#/t/' + id} title={title(id)}>
                        {id}
                      </a>
                    </span>
                  ))}
                  {ids.length === 1 && ' ' + title(ids[0]!)}
                  {shown.length < ids.length && (
                    <>
                      {' '}
                      and{' '}
                      <button type="button" className="plain" onClick={() => setAll([...all, key])}>
                        {ids.length - shown.length} more
                      </button>
                    </>
                  )}
                </span>
              </li>
            )
          )
        })}
      </ul>
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
