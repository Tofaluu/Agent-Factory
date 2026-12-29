import { useState } from 'react'
import { Rows } from './parts'
import type { State, Ticket } from './types'
import { plural } from './words'

let kept = '' // still there after opening a ticket and going back
const DAY = 864e5,
  dated = (t: Ticket) =>
    Date.parse((t.state === 'done' ? t.merged_at : null) ?? t.last_seen ?? t.first_commit ?? '') || 0
const groups: [string, State[]][] = [
  ['Needs you', ['needs you', 'approved']],
  ['Under way', ['running', 'sent back', 'waiting for review', 'in progress', 'blocked']],
  ['Went quiet', ['quiet']],
  ['Not started', ['not started']],
  ['Set aside', ['set aside']],
]

/** The Monday a moment belongs to. */
function week(at: number) {
  const d = new Date(at)
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
  return d.getTime()
}
const weekWords = (at: number) => {
  if (at < DAY * 7) return 'Done, date unknown'
  const ago = Math.round((week(Date.now()) - at) / DAY / 7)
  return ago === 0
    ? 'Done this week'
    : ago === 1
      ? 'Done last week'
      : 'Done in the week of ' +
        new Date(at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function AllPage({ tickets }: { tickets: Ticket[] }) {
  const [text, setText] = useState(kept),
    find = text.trim().toLowerCase(),
    newest = (list: Ticket[]) => [...list].sort((a, b) => dated(b) - dated(a))
  const done = newest(tickets.filter((t) => t.state === 'done')),
    weeks = [...new Set(done.map((t) => week(dated(t))))],
    hits = newest(tickets.filter((t) => `${t.id} ${t.title}`.toLowerCase().includes(find)))
  return (
    <>
      <div className="top">
        <h1>{plural(tickets.length, 'ticket')}</h1>
        <input
          type="search"
          autoComplete="off"
          aria-label="Find a ticket"
          placeholder="Find a ticket"
          value={text}
          onChange={(e) => setText((kept = e.target.value))}
        />
      </div>
      {find ? (
        <section>
          <h2 role="status">{plural(hits.length, 'match', 'matches')}</h2>
          <Rows tickets={hits} />
        </section>
      ) : (
        <>
          {groups.map(([name, states], i) => {
            const mine = newest(tickets.filter((t) => states.includes(t.state)))
            return (
              mine.length > 0 &&
              (i < 2 ? (
                <section key={name}>
                  <h2>{name}</h2>
                  <Rows tickets={mine} />
                </section>
              ) : (
                <Fold key={name} name={name} tickets={mine} />
              ))
            )
          })}
          {weeks.map((w, i) => {
            const mine = done.filter((t) => week(dated(t)) === w)
            return i === 0 ? (
              <section key={w}>
                <h2>
                  {weekWords(w)} <small>{mine.length}</small>
                </h2>
                <Rows tickets={mine} />
              </section>
            ) : (
              <Fold key={w} name={weekWords(w)} tickets={mine} />
            )
          })}
        </>
      )}
    </>
  )
}
const Fold = ({ name, tickets }: { name: string; tickets: Ticket[] }) => (
  <details>
    <summary>
      {name} <small>{tickets.length}</small>
    </summary>
    <Rows tickets={tickets} />
  </details>
)
