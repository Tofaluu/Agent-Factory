import { useState } from 'react'
import { useData } from './data'
import { Bars, Columns, Legend, Stacks, Waiting, type Column } from './parts'
import type { Costs, Kind, Patterns, Times } from './types'
import { causeWords, compact, kindWords, percent, plural, shortDay, span, toolWords } from './words'

const kinds: Kind[] = ['think', 'write', 'run', 'wait', 'you'],
  tools = ['codex', 'claude'] as const
const tabs = [
    ['/time', 'Time'],
    ['/tokens', 'Tokens'],
    ['/reviews', 'Reviews'],
  ] as const,
  ranges = [
    [1, 'Today'],
    [7, '7 days'],
    [30, '30 days'],
    [3650, 'All'],
  ] as const
let kept = 7

/** Every day between the first and the last, empty ones too. */
function byDay(days: string[], parts: (day: string) => Column['parts']): Column[] {
  const first = days[0],
    last = days[days.length - 1],
    out: Column[] = []
  if (!first || !last) return out
  for (
    const d = new Date(first + 'T12:00Z');
    d.toISOString().slice(0, 10) <= last;
    d.setUTCDate(d.getUTCDate() + 1)
  ) {
    const day = d.toISOString().slice(0, 10)
    out.push({ key: day, label: shortDay(day), parts: parts(day) })
  }
  return out
}

export function BottlenecksPage({ tab, bare }: { tab: string; bare: boolean }) {
  const [days, setDays] = useState(kept)
  return (
    <>
      <div className="bar tabs">
        <nav className="pick" aria-label="Kind of bottleneck">
          {tabs
            .filter(([to]) => !bare || to !== '/reviews')
            .map(([to, name]) => (
              <a key={to} href={'#' + to} aria-current={tab === to ? 'page' : undefined}>
                {name}
              </a>
            ))}
        </nav>
        {tab !== '/reviews' && (
          <div className="pick" role="group" aria-label="How much time to show">
            {ranges.map(([n, name]) => (
              <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays((kept = n))}>
                {name}
              </button>
            ))}
          </div>
        )}
      </div>
      {tab === '/tokens' ? (
        <Tokens days={days} bare={bare} />
      ) : tab === '/reviews' ? (
        <Reviews />
      ) : (
        <Time days={days} bare={bare} />
      )}
    </>
  )
}

function Time({ days, bare }: { days: number; bare: boolean }) {
  const { data, error } = useData<Times>('/api/time?days=' + days)
  if (!data) return <Waiting error={error} />
  const at = new Map(data.days.map((d) => [d.day + d.kind, d.seconds])),
    used = kinds.filter((k) => data.days.some((d) => d.kind === k)),
    all = data.days.reduce((n, d) => n + d.seconds, 0)
  const sum = used
    .map((k) => ({ k, n: data.days.reduce((n, d) => n + (d.kind === k ? d.seconds : 0), 0) }))
    .sort((a, b) => b.n - a.n)
  if (!all) return <h1>No work in this time</h1>
  return (
    <>
      <h1>{span(all)} of agent time</h1>
      <Stacks
        rows={sum.map(({ k, n }) => ({
          key: k,
          label: (
            <>
              <i className={'dot k-' + k} />
              {kindWords[k]}
            </>
          ),
          text: `${span(n)}, ${percent(n, all)}`,
          parts: [{ name: kindWords[k], tone: 'k-' + k, size: n, text: span(n) }],
        }))}
      />
      <p className="quiet">
        Thinking is what is left between the recorded steps, so it includes waiting for the model.
      </p>
      {days > 1 && (
        <>
          <h2>By day</h2>
          <Columns
            columns={byDay([...new Set(data.days.map((d) => d.day))], (day) =>
              used.map((k) => ({ name: kindWords[k], tone: 'k-' + k, size: (at.get(day + k) ?? 0) / 3600 })),
            )}
            format={(n) => (n ? (n % 1 ? span(n * 3600) : n + ' h') : '0')}
            title="Time by day"
          />
        </>
      )}
      <div className="two">
        <section>
          <h2>Commands that took the most time</h2>
          {data.runs.length ? (
            <Stacks
              rows={data.runs.map((r) => ({
                key: r.names.join(),
                label: (
                  <span title={r.names.join(', ')}>
                    {r.names.slice(0, 3).join(', ')}
                    {r.names.length > 3 && ` and ${r.names.length - 3} more`}
                  </span>
                ),
                text: `${span(r.seconds)}, ${r.times}×`,
                parts: [{ name: 'Running', tone: 'k-run', size: r.seconds, text: span(r.seconds) }],
              }))}
            />
          ) : (
            <p>Nothing over a minute.</p>
          )}
        </section>
        {bare ? (
          <section>
            <h2>Projects that took the longest</h2>
            <Stacks
              rows={data.projects.map((p) => ({
                key: p.id,
                label: p.id,
                text: span(p.seconds),
                parts: kinds.map((k) => ({
                  name: kindWords[k],
                  tone: 'k-' + k,
                  size: p.kinds[k] ?? 0,
                  text: span(p.kinds[k] ?? 0),
                })),
              }))}
            />
          </section>
        ) : (
          <section>
            <h2>Tickets that took the longest</h2>
            {data.tickets.length ? (
              <Stacks
                rows={data.tickets.map((t) => ({
                  key: t.id,
                  label: (
                    <>
                      <a href={'#/t/' + t.id}>{t.id}</a> {t.title}
                    </>
                  ),
                  text: span(t.seconds),
                  parts: kinds.map((k) => ({
                    name: kindWords[k],
                    tone: 'k-' + k,
                    size: t.kinds[k] ?? 0,
                    text: span(t.kinds[k] ?? 0),
                  })),
                }))}
              />
            ) : (
              <p>No work on a ticket.</p>
            )}
          </section>
        )}
      </div>
      <h2>Run again and again</h2>
      {data.often.length ? (
        <Bars
          rows={data.often.map((r) => ({
            key: r.name,
            label: r.name,
            size: r.times,
            tone: 'k-run',
            text: `${r.times}×`,
          }))}
        />
      ) : (
        <p>Nothing ran twice.</p>
      )}
    </>
  )
}

const workWords: Record<string, string> = {
  'main conversations': 'Main conversations',
  'work without a ticket': 'Work without a ticket',
  'not connected': 'Not known',
  helpers: 'Helpers',
  reviewing: 'Reviews',
  building: 'Building',
  'helping on a ticket': 'Helpers on a ticket',
}

function Tokens({ days, bare }: { days: number; bare: boolean }) {
  const { data, error } = useData<Costs>('/api/costs?days=' + days)
  if (!data) return <Waiting error={error} />
  const { work, tickets, folders, sessions } = data,
    sum = (key: 'new_input' | 'reused_input' | 'output') => work.reduce((n, w) => n + w[key], 0),
    all = sum('new_input'),
    read = all + sum('reused_input'),
    size = (s: { new_input: number; reused_input: number }) => s.new_input + s.reused_input
  const rows = [...new Set(work.map((w) => w.work))]
      .map((name) => ({
        name,
        of: tools.map((t) => work.find((w) => w.work === name && w.tool === t)?.new_input ?? 0),
      }))
      .sort((a, b) => b.of[0]! + b.of[1]! - a.of[0]! - a.of[1]!),
    biggest = sessions[0]
  if (!read) return <h1>No tokens in this time</h1>
  return (
    <>
      <h1>{compact(all)} new tokens read</h1>
      <p className="big quiet">
        {compact(sum('reused_input'))} read again, {compact(sum('output'))} written
      </p>
      {biggest && size(biggest) > 0.25 * read && (
        <p className="tellme">
          One {toolWords[biggest.tool]} conversation from {shortDay(biggest.started_at)} read{' '}
          {percent(size(biggest), read)} of everything. A fresh one costs less.
        </p>
      )}
      {days > 1 && (
        <>
          <h2>By day</h2>
          <Columns
            columns={byDay([...new Set(data.days.map((d) => d.day))], (day) =>
              tools.map((t) => ({
                name: toolWords[t],
                tone: t,
                size: data.days.find((x) => x.day === day && x.tool === t)?.new_input ?? 0,
              })),
            )}
            format={compact}
            title="New tokens by day"
          />
        </>
      )}
      <h2 className="with">
        What they went to <Legend of={tools.map((t) => [t, toolWords[t]])} />
      </h2>
      <Stacks
        rows={rows.map((r) => ({
          key: r.name,
          label: workWords[bare && r.name === 'work without a ticket' ? 'helpers' : r.name] ?? r.name,
          text: tools
            .map((t, i) => (r.of[i] ? `${toolWords[t]} ${compact(r.of[i]!)}` : ''))
            .filter(Boolean)
            .join(', '),
          parts: tools.map((t, i) => ({
            name: toolWords[t],
            tone: t,
            size: r.of[i]!,
            text: compact(r.of[i]!),
          })),
        }))}
      />
      {bare ? (
        <>
          <h2>Projects that used the most</h2>
          <Bars
            rows={folders.map((f) => ({
              key: f.folder,
              label: f.folder,
              size: f.new_input,
              text: compact(f.new_input),
            }))}
          />
        </>
      ) : (
        <>
          <h2 className="with">
            Tickets that used the most{' '}
            <Legend
              of={[
                ['part-a', 'Building and helping'],
                ['part-b', 'Reviews'],
              ]}
            />
          </h2>
          <Stacks
            rows={tickets.slice(0, 10).map((t) => ({
              key: t.id,
              label: (
                <>
                  <a href={'#/t/' + t.id}>{t.id}</a> {t.title}
                </>
              ),
              text: compact(t.new_input),
              parts: [
                {
                  name: 'Building and helping',
                  tone: 'part-a',
                  size: t.new_input - t.review_input,
                  text: compact(t.new_input - t.review_input),
                },
                { name: 'Reviews', tone: 'part-b', size: t.review_input, text: compact(t.review_input) },
              ],
            }))}
          />
        </>
      )}
      {!bare && folders.length > 0 && (
        <details>
          <summary>
            Work without a ticket{' '}
            <small>
              {plural(
                folders.reduce((n, f) => n + f.folders, 0),
                'folder',
              )}
            </small>
          </summary>
          <Bars
            rows={folders.map((f) => ({
              key: f.folder,
              label: f.name ?? f.folder,
              size: f.new_input,
              text: compact(f.new_input),
            }))}
          />
        </details>
      )}
      <details>
        <summary>Longest conversations</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {['Conversation', 'Days', 'New', 'Read again', 'Written'].map((h) => (
                  <th key={h} scope="col">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td>
                    {toolWords[s.tool]}
                    {s.agent !== s.tool && `, ${s.agent}`}
                    {s.ticket_id && (
                      <>
                        , <a href={'#/t/' + s.ticket_id}>{s.ticket_id}</a>
                      </>
                    )}
                  </td>
                  <td>
                    {shortDay(s.started_at)} to {shortDay(s.last_day)}
                  </td>
                  <td>{compact(s.new_input)}</td>
                  <td>{compact(s.reused_input)}</td>
                  <td>{compact(s.output)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  )
}

function Reviews() {
  const { data, error } = useData<Patterns>('/api/patterns')
  if (!data) return <Waiting error={error} />
  const { weeks, rounds, causes, repeats, builders, checks } = data,
    sum = (n: number[]) => n.reduce((a, b) => a + b, 0),
    tickets = sum(weeks.map((w) => w.tickets)),
    atOnce = sum(weeks.map((w) => w.at_once)),
    open = causes.find((c) => c.cause === 'none')?.findings ?? 0
  const topics = [...new Set(repeats.map((r) => r.topic))]
    .map((topic) => ({ topic, on: repeats.filter((r) => r.topic === topic) }))
    .sort((a, b) => sum(b.on.map((r) => r.reviews)) - sum(a.on.map((r) => r.reviews)))
  if (!tickets) return <h1>No reviews yet</h1>
  return (
    <>
      <h1>{percent(atOnce, tickets)} of tickets pass their first review</h1>
      <div className="two">
        <section>
          <h2>Why work was sent back</h2>
          <Bars
            rows={causes
              .filter((c) => c.cause !== 'none')
              .map((c) => ({
                key: c.cause,
                label: causeWords[c.cause as keyof typeof causeWords],
                size: c.findings,
                text: `${c.findings}×`,
              }))}
          />
          {open > 0 && (
            <p>
              <a href="#/reasons">Choose a reason for {open} more</a>
            </p>
          )}
        </section>
        <section>
          <h2>Reviews until done</h2>
          <Bars
            rows={rounds.map((r) => ({
              key: String(r.reviews),
              label: r.reviews === 6 ? '6 or more' : plural(r.reviews, 'review'),
              size: r.tickets,
              text: plural(r.tickets, 'ticket'),
            }))}
          />
        </section>
        <section>
          <h2>Problems that kept coming back</h2>
          {topics.length ? (
            <ul className="plainlist">
              {topics.slice(0, 8).map((t) => (
                <li key={t.topic}>
                  <b>{t.topic}</b>
                  <span className="quiet">
                    {t.on.length > 1 ? ' on ' : ' '}
                    {t.on.map((r, i) => (
                      <span key={r.id}>
                        {i > 0 && ', '}
                        <a href={'#/t/' + r.id}>{r.id}</a>
                        {t.on.length === 1 && `, ${r.reviews} of ${r.of_reviews} reviews`}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>None.</p>
          )}
        </section>
        <section>
          <h2>Checks that failed most</h2>
          {checks.length ? (
            <Bars
              rows={checks
                .slice(0, 8)
                .map((c) => ({
                  key: c.suite,
                  label: c.suite,
                  size: c.failures,
                  text: `${c.failures} of ${c.runs}${c.timeouts ? ', too slow ' + c.timeouts + '×' : ''}`,
                }))}
            />
          ) : (
            <p>None.</p>
          )}
        </section>
        <section>
          <h2>Passed at once, by week</h2>
          <Bars
            rows={weeks.map((w) => ({
              key: w.week,
              label: shortDay(w.week),
              size: w.at_once / w.tickets,
              text: `${percent(w.at_once, w.tickets)} of ${w.tickets}`,
            }))}
          />
        </section>
        <section>
          <h2>Passed at once, by builder</h2>
          <Bars
            rows={builders.map((b) => ({
              key: b.builder,
              label: b.builder,
              size: b.at_once / b.tickets,
              text: `${percent(b.at_once, b.tickets)} of ${b.tickets}`,
            }))}
          />
        </section>
      </div>
    </>
  )
}
