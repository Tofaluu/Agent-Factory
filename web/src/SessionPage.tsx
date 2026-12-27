import { useData } from './data'
import { Bars, Legend, Stacks, Waiting } from './parts'
import type { Session } from './types'
import { ago, called, compact, kindWords, money, plural, sessionPage, span, toolWords, when } from './words'

/** One conversation or helper: what it was for, and what its time and tokens went to. */
export function SessionPage({ id }: { id: string }) {
  const { data: s, error } = useData<Session>('/api/session?id=' + encodeURIComponent(id))
  if (!s) return <Waiting error={error} />
  const worked = s.time.reduce((n, t) => n + t.seconds, 0),
    parts = s.tickets.filter((t) => t.id || t.folder)
  return (
    <>
      <p className="quiet">
        {toolWords[s.tool]} {s.parent ? 'helper' : 'conversation'}
        {s.model && `, ${s.model}`}
        {s.parent && (
          <>
            , started by <a href={sessionPage(s.parent)}>{s.parent_name}</a>
          </>
        )}
        {s.ticket_id && (
          <>
            , for <a href={'#/t/' + s.ticket_id}>{s.ticket_id}</a> {s.title}
          </>
        )}
        {!s.ticket_id && s.folder && `, in ${s.folder}`}
      </p>
      <h1>{called(s)}</h1>
      <p className="big">
        Began {when(s.started_at)}, last active {ago(s.last_active)}.
      </p>
      <p>
        {s.dollars > 0 && <b>{money(s.dollars)} at API prices. </b>}
        {compact(s.new_input)} new tokens, {compact(s.reused_input)} read again, {compact(s.output)} written.
      </p>
      {worked > 0 && (
        <>
          <h2 className="with">
            {span(worked)} of work <Legend of={s.time.map((t) => ['k-' + t.kind, kindWords[t.kind]])} />
          </h2>
          <Stacks
            rows={[
              {
                key: 'time',
                label: '',
                text: s.time.map((t) => `${kindWords[t.kind]} ${span(t.seconds)}`).join(', '),
                parts: s.time.map((t) => ({
                  name: kindWords[t.kind],
                  tone: 'k-' + t.kind,
                  size: t.seconds,
                  text: span(t.seconds),
                })),
              },
            ]}
          />
        </>
      )}
      <div className="two">
        {s.runs.length > 0 && (
          <section>
            <h2>What it ran</h2>
            <Bars
              rows={s.runs.map((r) => ({
                key: r.name,
                label: r.name,
                size: r.seconds,
                text: `${span(r.seconds)}, ${r.times}×${r.failed ? `, ${r.failed} failed` : ''}`,
              }))}
            />
          </section>
        )}
        {s.files.length > 0 && (
          <section>
            <h2>Files it wrote</h2>
            <Bars
              rows={s.files.map((f) => ({ key: f.name, label: f.name, size: f.times, text: `${f.times}×` }))}
            />
          </section>
        )}
        {!s.ticket_id && parts.length > 0 && (
          <section>
            <h2>What it was about</h2>
            <Bars
              rows={s.tickets.map((t) => ({
                key: t.id ?? t.folder ?? '',
                label: t.id ? (
                  <>
                    <a href={'#/t/' + t.id}>{t.id}</a> {t.title}
                  </>
                ) : (
                  (t.folder ?? 'Not known')
                ),
                size: t.dollars || t.new_input,
                text: t.dollars ? money(t.dollars) : compact(t.new_input),
              }))}
            />
          </section>
        )}
        {s.helpers.length > 0 && (
          <section>
            <h2>{plural(s.helpers.length, 'helper')}</h2>
            <Bars
              rows={s.helpers.slice(0, 15).map((h) => ({
                key: h.id,
                label: <a href={sessionPage(h.id)}>{called(h)}</a>,
                size: h.dollars || h.new_input,
                text: h.dollars ? money(h.dollars) : compact(h.new_input),
              }))}
            />
            {s.helpers.length > 15 && <p className="quiet">And {s.helpers.length - 15} smaller ones.</p>}
          </section>
        )}
      </div>
    </>
  )
}
