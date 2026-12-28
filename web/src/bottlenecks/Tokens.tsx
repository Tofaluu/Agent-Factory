import { useState } from 'react'
import { useData } from '../data'
import { Bars, Columns, Legend, Stacks, Waiting } from '../parts'
import type { Costs, Tokens as Used, Tool } from '../types'
import { called, compact, money, percent, sessionPage, toolWords } from '../words'
import { byDay } from './days'

const every: Tool[] = ['codex', 'claude', 'agy']

const workWords: Record<string, string> = {
  'main conversations': 'Main conversations',
  'work without a ticket': 'Work without a ticket',
  'not connected': 'Not known',
  helpers: 'Helpers',
  reviewing: 'Reviews',
  building: 'Building',
  'helping on a ticket': 'Helpers on a ticket',
}

const total = (of: number[]) => of.reduce((n, x) => n + x, 0)

type Unit = 'dollars' | 'new_input'
let chosen: Unit = 'dollars'

/** What the agents used. Dollars weigh each kind of token by its price; tokens are what they newly read. */
const WORTH = 50_000_000 // tokens read again; below that a fresh conversation saves next to nothing

export function Tokens({ days, bare }: { days: number; bare: boolean }) {
  const { data, error } = useData<Costs>('/api/costs?days=' + days),
    [unit, setUnit] = useState(chosen)
  if (!data) return <Waiting error={error} />
  const { work, tickets, folders, models, sessions } = data,
    sum = (key: keyof Used) => work.reduce((n, w) => n + w[key], 0),
    paid = sum('dollars'),
    by: Unit = paid ? unit : 'new_input',
    show = by === 'dollars' ? money : compact,
    all = sum(by),
    most = <T extends Used>(rows: T[], n: number) => [...rows].sort((a, b) => b[by] - a[by]).slice(0, n),
    biggest = most(sessions, 1)[0]
  const tools = every.filter((t) => work.some((w) => w.tool === t))
  const rows = [...new Set(work.map((w) => w.work))]
    .map((name) => ({
      name,
      of: tools.map((t) => work.find((w) => w.work === name && w.tool === t)?.[by] ?? 0),
    }))
    .sort((a, b) => total(b.of) - total(a.of))
  if (!sum('new_input') && !sum('reused_input')) return <h1>No tokens in this time</h1>
  return (
    <>
      <div className="bar">
        <h1>{by === 'dollars' ? `${money(paid)} at API prices` : `${compact(all)} new tokens read`}</h1>
        {paid > 0 && (
          <div className="pick" role="group" aria-label="What to count">
            {(['dollars', 'new_input'] as const).map((u) => (
              <button key={u} type="button" aria-pressed={by === u} onClick={() => setUnit((chosen = u))}>
                {u === 'dollars' ? 'Dollars' : 'Tokens'}
              </button>
            ))}
          </div>
        )}
      </div>
      <p className="big quiet">
        {by === 'dollars' && `${compact(sum('new_input'))} new tokens, `}
        {compact(sum('reused_input'))} read again, {compact(sum('output'))} written
      </p>
      {by === 'dollars' && (
        <p className="quiet">
          With a subscription you do not pay this. It shows what weighs most.
          {sum('unpriced') > 0 &&
            ` ${compact(sum('unpriced'))} tokens of models without a known price are missing.`}
        </p>
      )}
      {biggest && biggest[by] > 0.25 * all && biggest.reused_input > WORTH && (
        <p className="tellme">
          One {toolWords[biggest.tool]} conversation, <a href={sessionPage(biggest.id)}>{called(biggest)}</a>,
          took {percent(biggest[by], all)} of everything. It read {compact(biggest.reused_input)} tokens of
          its own history again, and a fresh one starts without that.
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
                size: data.days.find((x) => x.day === day && x.tool === t)?.[by] ?? 0,
              })),
            )}
            format={show}
            title={by === 'dollars' ? 'Dollars by day' : 'New tokens by day'}
          />
        </>
      )}
      <h2 className="with">
        What it went to <Legend of={tools.map((t) => [t, toolWords[t]])} />
      </h2>
      <Stacks
        rows={rows.map((r) => ({
          key: r.name,
          label: workWords[bare && r.name === 'work without a ticket' ? 'helpers' : r.name] ?? r.name,
          text: tools
            .map((t, i) => (r.of[i] ? `${toolWords[t]} ${show(r.of[i]!)}` : ''))
            .filter(Boolean)
            .join(', '),
          parts: tools.map((t, i) => ({
            name: toolWords[t],
            tone: t,
            size: r.of[i]!,
            text: show(r.of[i]!),
          })),
        }))}
      />
      <div className="two">
        <section>
          <h2>Models</h2>
          <Bars
            rows={most(models, 8).map((m) => ({
              key: m.tool + m.model,
              label: m.model || 'Not known',
              size: m[by],
              text: by === 'dollars' && !m.dollars && m.unpriced ? 'no known price' : show(m[by]),
              tone: m.tool,
            }))}
          />
        </section>
        <section>
          <h2>Biggest conversations</h2>
          <Bars
            rows={most(sessions, 8).map((s) => ({
              key: s.id,
              label: <a href={sessionPage(s.id)}>{called(s)}</a>,
              size: s[by],
              text: show(s[by]),
              tone: s.tool,
            }))}
          />
        </section>
      </div>
      {bare ? (
        <>
          <h2>Projects that used the most</h2>
          <Bars
            rows={most(folders, 10).map((f) => ({
              key: f.folder,
              label: f.folder,
              size: f[by],
              text: show(f[by]),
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
            rows={most(tickets, 10).map((t) => {
              const reviews = by === 'dollars' ? t.review_dollars : t.review_input
              return {
                key: t.id,
                label: (
                  <>
                    <a href={'#/t/' + t.id}>{t.id}</a> {t.title}
                  </>
                ),
                text: show(t[by]),
                parts: [
                  {
                    name: 'Building and helping',
                    tone: 'part-a',
                    size: t[by] - reviews,
                    text: show(t[by] - reviews),
                  },
                  { name: 'Reviews', tone: 'part-b', size: reviews, text: show(reviews) },
                ],
              }
            })}
          />
        </>
      )}
      {!bare && folders.length > 0 && (
        <>
          <h2>Work without a ticket</h2>
          <Bars
            rows={most(folders, 8).map((f) => ({
              key: f.folder,
              label: f.name ?? f.folder,
              size: f[by],
              text: show(f[by]),
            }))}
          />
        </>
      )}
    </>
  )
}
