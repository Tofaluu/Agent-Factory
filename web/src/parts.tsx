import { useState, type CSSProperties, type ReactNode } from 'react'
import { put } from './data'
import type { Cause, Finding, Ticket } from './types'
import { ago, causeWords, plural, stateTone, stateWords } from './words'

export function Rows({ tickets }: { tickets: Ticket[] }) {
  return (
    <ul
      className="rows"
      style={{ '--id': Math.max(...tickets.map((t) => t.id.length)) + 1 + 'ch' } as CSSProperties}
    >
      {tickets.map((t) => (
        <li key={t.id}>
          <a href={'#/t/' + t.id}>
            <b>{t.id}</b>
            <span>
              {t.title}
              {t.state === 'needs you' && t.about && <small className="about">{t.about}</small>}
              {t.waits && ['needs you', 'blocked', 'quiet'].includes(t.state) && (
                <small>
                  <b>{t.state === 'needs you' ? 'Needs from you:' : 'Waits:'}</b> {t.waits}
                </small>
              )}
              {t.disagrees && t.state !== 'done' && t.state !== 'not started' && (
                <small>
                  Its own branch says “{t.status.split(' (')[0]}”, main says “{t.main_status?.split(' (')[0]}”
                </small>
              )}
            </span>
            <span>
              <span className={'tag ' + (stateTone[t.state] ?? '')}>{stateWords[t.state]}</span>
              {t.reviews > 0 && (
                <small>
                  {t.sent_back
                    ? `sent back in ${t.sent_back} of ${plural(t.reviews, 'review')}`
                    : plural(t.reviews, 'review')}
                </small>
              )}
            </span>
            <span className="when">
              {t.state === 'running'
                ? `${t.running_role} started ${ago(t.running_since)}`
                : ago(t.state === 'done' ? (t.merged_at ?? t.last_seen) : t.last_seen)}
            </span>
          </a>
        </li>
      ))}
    </ul>
  )
}

/** One finding and the reason for it, which the reader can change. */
export function Problem({
  finding: f,
  changed,
  children,
}: {
  finding: Finding
  changed: () => void
  children?: ReactNode
}) {
  const [error, setError] = useState(''),
    cut = f.summary.search(/(?<=\.)\s+(?=[A-Z`])/),
    topic = f.topic ?? f.name?.replaceAll('-', ' ')
  const choose = (cause: string) =>
    put('/api/labels', { finding_id: f.id, cause: cause || null }).then(
      () => {
        setError('')
        changed()
      },
      (e: Error) => setError(e.message),
    )
  return (
    <li>
      {children}
      {topic && <b className="topic">{topic}</b>}
      <span>
        <Words text={cut < 0 ? f.summary : f.summary.slice(0, cut)} />
      </span>
      {cut >= 0 && (
        <span className="quiet">
          <Words text={f.summary.slice(cut)} />
        </span>
      )}
      <label className="cause">
        Reason{' '}
        <select value={f.cause ?? ''} onChange={(e) => choose(e.target.value)}>
          <option value="">{f.yours ? 'Use the suggestion' : 'Not decided'}</option>
          {(Object.keys(causeWords) as Cause[]).map((c) => (
            <option key={c} value={c}>
              {causeWords[c]}
            </option>
          ))}
        </select>
        <span className="quiet">
          {f.yours
            ? 'set by you'
            : !f.cause
              ? ''
              : f.suggested_from === 'same name'
                ? 'as for others with this name'
                : 'suggested by Claude'}
        </span>
      </label>
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
    </li>
  )
}

/** The records mark code with backticks. */
export const Words = ({ text }: { text: string }) => (
  <>{text.split('`').map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part))}</>
)

export function Waiting({ error }: { error: string }) {
  return error ? (
    <p className="warn" role="alert">
      {error}
    </p>
  ) : (
    <p className="quiet">Loading…</p>
  )
}

/** One bar a row, with its number in words. The bar repeats the number, so it is hidden from screen readers. */
export function Bars({
  rows,
}: {
  rows: { key: string; label: ReactNode; size: number; text: string; tone?: string }[]
}) {
  const most = Math.max(0, ...rows.map((r) => r.size)) || 1
  return (
    <ul className="bars">
      {rows.map((r) => (
        <li key={r.key}>
          <span className="name">{r.label}</span>
          <span className="track" aria-hidden="true">
            <i className={r.tone} style={{ width: (100 * r.size) / most + '%' }} />
          </span>
          <span className="value">{r.text}</span>
        </li>
      ))}
    </ul>
  )
}

/** One bar a row, made of parts that share a scale. The numbers stand beside it. */
export function Stacks({
  rows,
}: {
  rows: {
    key: string
    label: ReactNode
    text: ReactNode
    parts: { name: string; tone: string; size: number; text: string }[]
  }[]
}) {
  const most = Math.max(0, ...rows.map((r) => r.parts.reduce((n, p) => n + p.size, 0))) || 1
  return (
    <ul className="stacks">
      {rows.map((r) => (
        <li key={r.key}>
          <span className="name">{r.label}</span>
          <span className="value">{r.text}</span>
          <span className="track" aria-hidden="true">
            {r.parts
              .filter((p) => p.size > 0)
              .map((p) => (
                <i
                  key={p.name}
                  className={p.tone}
                  style={{ width: (100 * p.size) / most + '%' }}
                  title={`${p.name} ${p.text}`}
                />
              ))}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** One bar for the whole, with a name and a number for each part. */
export function Whole({ parts }: { parts: { name: string; tone: string; size: number; text: string }[] }) {
  return (
    <div className="whole">
      <div aria-hidden="true">
        {parts.map((p) => (
          <i key={p.name} className={p.tone} style={{ flexGrow: p.size }} />
        ))}
      </div>
      <ul>
        {parts.map((p) => (
          <li key={p.name}>
            <i className={'dot ' + p.tone} />
            {p.name} <b>{p.text}</b>
          </li>
        ))}
      </ul>
    </div>
  )
}

export const Legend = ({ of }: { of: [string, string][] }) => (
  <ul className="key">
    {of.map(([tone, name]) => (
      <li key={name}>
        <i className={'dot ' + tone} />
        {name}
      </li>
    ))}
  </ul>
)

export interface Column {
  key: string
  label: string
  parts: { name: string; tone: string; size: number }[]
}
const tidy = (n: number) => {
  const p = 10 ** Math.floor(Math.log10(n))
  return ([1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((s) => s * p >= n) ?? 10) * p
}

/** Stacked columns over time. The table below holds the same numbers for keyboards and screen readers. */
export function Columns({
  columns,
  format,
  title,
}: {
  columns: Column[]
  format: (n: number) => string
  title: string
}) {
  const [at, setAt] = useState<number | null>(null)
  const total = (c: Column) => c.parts.reduce((n, p) => n + p.size, 0),
    top = tidy(Math.max(0, ...columns.map(total)) || 1)
  const names = columns[0]?.parts ?? [],
    every = Math.ceil(columns.length / 8),
    shown = at === null ? undefined : columns[at]
  return (
    <figure>
      <figcaption className="legend">
        {names.map((p) => (
          <span key={p.name}>
            <i className={p.tone} />
            {p.name}
          </span>
        ))}
      </figcaption>
      <div className="plot" aria-hidden="true" onMouseLeave={() => setAt(null)}>
        {[1, 0.5, 0].map((f) => (
          <span key={f} className="grid" style={{ bottom: f * 100 + '%' }}>
            {format(top * f)}
          </span>
        ))}
        <div className="columns">
          {columns.map((c, i) => (
            <div key={c.key} className={at === i ? 'on' : ''} onMouseEnter={() => setAt(i)}>
              <span className="stack" style={{ height: (100 * total(c)) / top + '%' }}>
                {c.parts
                  .filter((p) => p.size > 0)
                  .reverse()
                  .map((p) => (
                    <i key={p.name} className={p.tone} style={{ flexGrow: p.size }} />
                  ))}
              </span>
              {i % every === 0 && <span className="tick">{c.label}</span>}
            </div>
          ))}
        </div>
        {shown && at !== null && (
          <div
            className="tip"
            style={
              at < columns.length / 2
                ? { left: `calc(${(100 * (at + 1)) / columns.length}% + 8px)` }
                : { right: `calc(${100 - (100 * at) / columns.length}% + 8px)` }
            }
          >
            <b>{shown.label}</b>
            {shown.parts.map((p) => (
              <span key={p.name}>
                <i className={p.tone} />
                {p.name} {format(p.size)}
              </span>
            ))}
          </div>
        )}
      </div>
      <details>
        <summary>{title} as a table</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Day</th>
                {names.map((p) => (
                  <th scope="col" key={p.name}>
                    {p.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {columns.map((c) => (
                <tr key={c.key}>
                  <td>{c.label}</td>
                  {c.parts.map((p) => (
                    <td key={p.name}>{p.size.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}
