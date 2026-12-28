import { useState } from 'react'
import { put, recent, useData } from './data'
import { Waiting } from './parts'
import type { Change, Compared, Measure } from './types'
import { causeWords, compact, percent, plural, shortDay } from './words'

const names: Record<Measure['key'], { is: string; hint: string }> = {
  at_once: { is: 'Passed the first review', hint: '' },
  reviews: { is: 'Done within two reviews', hint: '' },
  hours: { is: 'First commit to merge', hint: 'half were faster' },
  tokens: { is: 'New tokens for each ticket', hint: 'half used fewer' },
}
const found: Record<Measure['key'], [string, string]> = {
  at_once: ['More tickets pass at once', 'Fewer tickets pass at once'],
  reviews: ['More tickets are done within two reviews', 'Fewer tickets are done within two reviews'],
  hours: ['Tickets merge faster', 'Tickets take longer to merge'],
  tokens: ['Tickets use fewer tokens', 'Tickets use more tokens'],
}
const verdicts: Record<Measure['verdict'], [string, string]> = {
  better: ['Likely better', 'good'],
  worse: ['Likely worse', 'bad'],
  unclear: ['No clear difference', ''],
  'too few': ['Too few tickets to say', ''],
}
const say = (key: Measure['key'], n: number | null) =>
  n === null
    ? 'none'
    : key === 'at_once' || key === 'reviews'
      ? percent(n, 1)
      : key === 'tokens'
        ? compact(n)
        : n < 1
          ? Math.round(n * 60) + ' min'
          : n.toFixed(1) + ' h'

const day = (back = 0, from?: string) => {
  const d = from ? new Date(from + 'T12:00') : new Date()
  d.setDate(d.getDate() - back)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const between = (a: string, b: string) =>
  Math.round((Date.parse(b + 'T12:00Z') - Date.parse(a + 'T12:00Z')) / 864e5)
type Spans = [string, string, string, string]
/** The days since a change, today included, against as many days before it. Two weeks at most. */
const around = (at: string): Spans => {
  const n = Math.min(14, Math.max(1, between(at, day()) + 1))
  return [day(n, at), day(1, at), at, day(1 - n, at)]
}
const week = (): Spans => [day(13), day(7), day(6), day()]
const period = (a: string, b: string) => (a === b ? shortDay(a) : `${shortDay(a)} to ${shortDay(b)}`)

let kept: { mode: string; own: Spans } = { mode: 'week', own: week() } // still there after looking at another page

const pathOf = ([bf, bt, af, at]: Spans) =>
  `/api/compare?before_from=${bf}&before_to=${bt}&after_from=${af}&after_to=${at}`

/** What this page reads first. */
export function comparePaths() {
  const list = recent('/api/changes')?.data as Change[] | undefined,
    change = list?.find((c) => String(c.id) === kept.mode)
  return ['/api/changes', pathOf(change ? around(change.day) : kept.mode === 'own' ? kept.own : week())]
}

export function ComparePage() {
  const [pick, setPick] = useState(kept),
    choose = (part: Partial<typeof kept>) => setPick((kept = { ...pick, ...part }))
  const list = useData<Change[]>('/api/changes'),
    change = list.data?.find((c) => String(c.id) === pick.mode)
  const spans = change ? around(change.day) : pick.mode === 'own' ? pick.own : week(),
    [bf, bt, af, at] = spans,
    valid = spans.every(Boolean) && bf <= bt && af <= at
  const { data, error } = useData<Compared>(valid ? pathOf(spans) : null)
  const clear = data?.measures.filter((m) => m.verdict === 'better' || m.verdict === 'worse') ?? [],
    few = data?.measures.every((m) => m.verdict === 'too few')
  const better = clear.filter((m) => m.verdict === 'better').length,
    worse = clear.length - better
  const title = !data
    ? 'Did it get better?'
    : clear.length > 2
      ? worse && better
        ? `Better in ${better}, worse in ${worse} of 4 measures`
        : `${better ? 'Better' : 'Worse'} in ${clear.length === 4 ? 'all' : '3 of'} 4 measures`
      : clear.length
        ? clear
            .map((m, i) => {
              const text = found[m.key][m.verdict === 'better' ? 0 : 1]
              return i ? text.replace(/^Tickets /, '').replace(/^More|^Fewer/, (w) => w.toLowerCase()) : text
            })
            .join(' and ')
        : few
          ? 'Too few tickets to say'
          : 'No clear difference'
  return (
    <>
      <h1>{title}</h1>
      <div className="filters">
        <label>
          Compare
          <select
            value={change ? pick.mode : pick.mode === 'own' ? 'own' : 'week'}
            onChange={(e) =>
              choose({ mode: e.target.value, own: e.target.value === 'own' ? spans : pick.own })
            }
          >
            <option value="week">This week with the week before</option>
            {list.data?.map((c) => (
              <option key={c.id} value={c.id}>
                Before and after: {c.text} ({shortDay(c.day)})
              </option>
            ))}
            <option value="own">Two periods I choose</option>
          </select>
        </label>
        {pick.mode === 'own' &&
          (['First period from', 'to', 'Second period from', 'to'] as const).map((label, i) => (
            <label key={i}>
              {label}
              <input
                type="date"
                value={spans[i]}
                max={day()}
                aria-label={`${i < 2 ? 'First' : 'Second'} period ${i % 2 ? 'to' : 'from'}`}
                onChange={(e) =>
                  choose({ own: spans.map((s, k) => (k === i ? e.target.value : s)) as Spans })
                }
              />
            </label>
          ))}
      </div>
      {!valid ? (
        <p className="warn">Each period needs a first and a last day, in that order.</p>
      ) : !data ? (
        <Waiting error={error} />
      ) : (
        <>
          {error && <Waiting error={error} />}
          {data.first_day && bf < data.first_day && (
            <p className="quiet">
              The records start on {shortDay(data.first_day)}, so the first period is not complete.
            </p>
          )}
          <div className="scroll">
            <table className="compare">
              <thead>
                <tr>
                  <th scope="col">Tickets</th>
                  <th scope="col">{period(bf, bt)}</th>
                  <th scope="col">{period(af, at)}</th>
                  <th scope="col">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {data.measures.map((m) => (
                  <tr key={m.key}>
                    <th scope="row">
                      {names[m.key].is}
                      {names[m.key].hint && <small>{names[m.key].hint}</small>}
                    </th>
                    <td data-label={period(bf, bt)}>
                      <b>{say(m.key, m.before)}</b>
                      <small>{plural(m.n_before, 'ticket')}</small>
                    </td>
                    <td data-label={period(af, at)}>
                      <b>{say(m.key, m.after)}</b>
                      <small>{plural(m.n_after, 'ticket')}</small>
                    </td>
                    <td>
                      <span className={'tag ' + verdicts[m.verdict][1]}>{verdicts[m.verdict][0]}</span>
                    </td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">Tickets merged</th>
                  <td data-label={period(bf, bt)}>
                    <b>{data.finished[0]}</b>
                  </td>
                  <td data-label={period(af, at)}>
                    <b>{data.finished[1]}</b>
                  </td>
                  <td />
                </tr>
                <tr>
                  <th scope="row">All new tokens</th>
                  <td data-label={period(bf, bt)}>
                    <b>{compact(data.tokens[0])}</b>
                  </td>
                  <td data-label={period(af, at)}>
                    <b>{compact(data.tokens[1])}</b>
                  </td>
                  <td />
                </tr>
              </tbody>
            </table>
          </div>
          <p className="quiet">
            “Likely” means that chance rarely makes such a difference. It does not say why: the tickets differ
            too.
          </p>
          <Causes data={data} spans={spans} />
        </>
      )}
      <Changes list={list.data ?? []} again={list.again} show={(id) => choose({ mode: String(id) })} />
    </>
  )
}

function Causes({ data, spans: [bf, bt, af, at] }: { data: Compared; spans: Spans }) {
  const rows = data.causes.filter((c) => c.before + c.after > 0),
    sum = (k: 'before' | 'after') => rows.reduce((n, c) => n + c[k], 0),
    all = { before: sum('before'), after: sum('after') }
  if (!rows.some((c) => c.cause !== 'none')) return null
  return (
    <>
      <h2>Why work was sent back</h2>
      <p className="legend">
        <span>
          <i className="was" />
          {period(bf, bt)}
        </span>
        <span>
          <i />
          {period(af, at)}
        </span>
      </p>
      <ul className="bars pairs">
        {rows.map((c) => (
          <li key={c.cause}>
            <span className="name">{c.cause === 'none' ? 'No reason yet' : causeWords[c.cause]}</span>
            <span className="track" aria-hidden="true">
              {(['before', 'after'] as const).map((k) => (
                <i key={k} className={k === 'before' ? 'was' : ''} style={{ width: percent(c[k], all[k]) }} />
              ))}
            </span>
            <span className="value">
              {percent(c.before, all.before)}, then {percent(c.after, all.after)}
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}

function Changes({ list, again, show }: { list: Change[]; again: () => void; show: (id: number) => void }) {
  const [text, setText] = useState(''),
    [at, setAt] = useState(day()),
    [error, setError] = useState('')
  const run = (doing: Promise<unknown>, then = () => {}) =>
    doing.then(
      () => {
        setError('')
        then()
        again()
      },
      (e: Error) => setError(e.message),
    )
  return (
    <section>
      <h2>What you changed</h2>
      <p className="quiet">Note a new rule or reviewer, then compare before and after.</p>
      <form
        className="filters"
        onSubmit={(e) => {
          e.preventDefault()
          if (text.trim())
            run(
              put<{ id: number }>('/api/changes', { day: at, text }, 'POST').then((made) => show(made.id)),
              () => setText(''),
            )
        }}
      >
        <label>
          Change
          <input
            value={text}
            maxLength={200}
            required
            placeholder="Reviews by another model"
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <label>
          Since
          <input type="date" value={at} max={day()} required onChange={(e) => setAt(e.target.value)} />
        </label>
        <button type="submit">Add</button>
      </form>
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
      {list.length > 0 && (
        <ul className="changes">
          {list.map((c) => (
            <li key={c.id}>
              <span className="when">{shortDay(c.day)}</span> <span>{c.text}</span>
              <button
                type="button"
                className="plain"
                onClick={() => {
                  show(c.id)
                  scrollTo(0, 0)
                }}
              >
                Compare<span className="unseen"> before and after {c.text}</span>
              </button>
              <button
                type="button"
                className="plain"
                onClick={() => run(put('/api/changes/' + c.id, undefined, 'DELETE'))}
              >
                Remove<span className="unseen"> {c.text}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
