import { useData } from '../data'
import { Bars, Columns, Legend, Stacks, Waiting } from '../parts'
import type { Costs } from '../types'
import { compact, percent, shortDay, toolWords } from '../words'
import { byDay } from './days'

const tools = ['codex', 'claude'] as const

const workWords: Record<string, string> = {
  'main conversations': 'Main conversations',
  'work without a ticket': 'Work without a ticket',
  'not connected': 'Not known',
  helpers: 'Helpers',
  reviewing: 'Reviews',
  building: 'Building',
  'helping on a ticket': 'Helpers on a ticket',
}

export function Tokens({ days, bare }: { days: number; bare: boolean }) {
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
      <div className="two">
        {!bare && folders.length > 0 && (
          <section>
            <h2>Work without a ticket</h2>
            <Bars
              rows={folders.slice(0, 8).map((f) => ({
                key: f.folder,
                label: f.name ?? f.folder,
                size: f.new_input,
                text: compact(f.new_input),
              }))}
            />
          </section>
        )}
        <section>
          <h2>Biggest conversations</h2>
          <Bars
            rows={[...sessions]
              .sort((a, b) => b.new_input - a.new_input)
              .map((s) => ({
                key: s.id,
                label: `${toolWords[s.tool]}: ${s.goal ?? s.ticket_id ?? (s.agent === s.tool ? shortDay(s.started_at) : s.agent)}`,
                size: s.new_input,
                text: compact(s.new_input),
              }))}
          />
        </section>
      </div>
      <details>
        <summary>These conversations in numbers</summary>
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
