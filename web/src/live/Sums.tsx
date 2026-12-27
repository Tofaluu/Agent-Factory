import type { Lane } from '../types'
import { compact, kindWords, span } from '../words'
import { repeats, share, spent } from './time'

interface Sum {
  key: string
  name: string
  size: number
  text: string
  tone?: string
}

/** Below the rows: the same hours added up. */
export function Sums({ lanes, at }: { lanes: Lane[]; at: number }) {
  const time = share(lanes, at).map(([kind, seconds]) => ({
      key: kind,
      name: kindWords[kind],
      size: seconds,
      text: span(seconds),
      tone: 'k-' + kind,
    })),
    tokens = lanes
      .map((lane) => ({ lane, sum: spent(lane, at) }))
      .filter(({ sum }) => sum > 0)
      .sort((a, b) => b.sum - a.sum)
      .slice(0, 5)
      .map(({ lane, sum }) => ({
        key: lane.id,
        name: whole(lane),
        size: sum,
        text: compact(sum),
        tone: 'plain-bar',
      })),
    runs = repeats(lanes, at, 60)
      .slice(0, 5)
      .map((run) => ({
        key: run.name,
        name: run.name,
        size: run.seconds,
        text: `${span(run.seconds)}, ${run.times}×${run.failed ? `, ${run.failed} failed` : ''}`,
        tone: 'k-run',
      }))
  return (
    <div className="three">
      <List title="Where time goes" rows={time} empty="Nothing yet" />
      <List title="Most tokens" rows={tokens} empty="Nothing yet" />
      <List title="Run again and again" rows={runs} empty="Nothing worth a look" />
    </div>
  )
}

function whole({ name, ticket, about }: Lane) {
  if (ticket) return name.includes(ticket) ? name : `${name} ${ticket}`
  return about ? `${name}, ${about}` : name
}

function List({ title, rows, empty }: { title: string; rows: Sum[]; empty: string }) {
  const most = Math.max(1, ...rows.map((row) => row.size))
  return (
    <section>
      <h2>{title}</h2>
      {!rows.length && <p className="quiet">{empty}</p>}
      <ul className="sums">
        {rows.map((row) => (
          <li key={row.key}>
            <span title={row.name}>{row.name}</span>
            <b>{row.text}</b>
            <div aria-hidden="true">
              <i className={row.tone} style={{ width: (100 * row.size) / most + '%' }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
