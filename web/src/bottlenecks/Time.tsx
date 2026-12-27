import { Conclusions } from '../Conclusions'
import { useData } from '../data'
import { kinds } from '../live/time'
import { Columns, Stacks, Waiting, Whole } from '../parts'
import type { Times } from '../types'
import { commandName, commandPage, kindWords, percent, span } from '../words'
import { byDay } from './days'

export function Time({ days, bare }: { days: number; bare: boolean }) {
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
      <Conclusions days={days} />
      <h2>Where it went</h2>
      <Whole
        parts={sum.map(({ k, n }) => ({
          tone: 'k-' + k,
          name: kindWords[k],
          size: n,
          text: `${span(n)}, ${percent(n, all)}`,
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
          <h2>Commands that agents waited for most</h2>
          {data.runs.length ? (
            <Stacks
              rows={data.runs.map((r) => ({
                key: r.name,
                label: (
                  <>
                    <a href={commandPage(r.name)}>{commandName(r)}</a>
                    {r.purpose?.name && <span className="purpose">{r.purpose.name}</span>}
                  </>
                ),
                text: `${span(r.seconds)}, ${r.times}×${r.failed ? `, ${r.failed} failed` : ''}`,
                parts: [{ name: 'Running', tone: 'k-run', size: r.seconds, text: span(r.seconds) }],
              }))}
            />
          ) : (
            <p>Nothing over a minute.</p>
          )}
          {data.unnamed >= 60 && (
            <p className="quiet">
              {span(data.unnamed)} more went to commands without a name: code written on the spot, and looking
              at files.
            </p>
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
    </>
  )
}
