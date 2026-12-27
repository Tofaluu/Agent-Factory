import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'
import { chooseDays } from './bottlenecks/days'
import { useData } from './data'
import { find, near } from './find'
import { Waiting, Words } from './parts'
import type { Names, Ticket } from './types'
import { called, commandName, commandPage, plural, sessionPage, shortDay, span, toolWords } from './words'

/** Searches the names of everything. The text of conversations is not kept, so it is not searched. */
export function FindPage({ asked, tickets }: { asked: string; tickets: Ticket[] }) {
  const [text, setText] = useState(asked),
    { data, error } = useData<Names>('/api/names', 60000),
    box = useRef<HTMLInputElement>(null)
  useEffect(() => box.current?.focus(), [])
  const type = (value: string) => {
    setText(value)
    history.replaceState(null, '', '#/find/' + encodeURIComponent(value)) // "back" returns to what was searched
  }
  const got = data && find(text, data, tickets),
    none = got && text.trim() && Object.values(got).every((part) => !part.of)
  return (
    <>
      <h1>Search</h1>
      <input
        ref={box}
        type="search"
        className="find"
        aria-label="Search"
        placeholder="A ticket, conversation, file, command or problem"
        value={text}
        onChange={(event) => type(event.target.value)}
      />
      {!data && <Waiting error={error} />}
      <div aria-live="polite">{none && <p>Nothing has these words in its name.</p>}</div>
      {got && (
        <div className="found">
          <Group title="Tickets" of={got.tickets.of}>
            {got.tickets.shown.map((t) => (
              <li key={t.id}>
                <a href={'#/t/' + t.id}>{t.id}</a> {t.title}
              </li>
            ))}
          </Group>
          <Group title="Conversations and helpers" of={got.sessions.of}>
            {got.sessions.shown.map((s) => (
              <li key={s.id}>
                <a href={sessionPage(s.id)}>{called(s)}</a>{' '}
                <span className="quiet">
                  {toolWords[s.tool]}, {shortDay(s.started_at)}
                  {s.ticket_id && `, ${s.ticket_id}`}
                </span>
              </li>
            ))}
          </Group>
          <Group title="Files" of={got.files.of}>
            {got.files.shown.map((f) => (
              <li key={f.name}>
                {f.name}{' '}
                <span className="quiet">
                  written {plural(f.times, 'time')}, last {shortDay(f.last)}
                  {f.tickets.length > 0 && ', for '}
                </span>
                {f.tickets.slice(0, 5).map((id, i) => (
                  <Fragment key={id}>
                    {i > 0 && ', '}
                    <a href={'#/t/' + id}>{id}</a>
                  </Fragment>
                ))}
                {f.tickets.length > 5 && <span className="quiet"> and {f.tickets.length - 5} more</span>}
              </li>
            ))}
          </Group>
          <Group title="Commands" of={got.commands.of}>
            {got.commands.shown.map((c) => (
              <li key={c.name}>
                <a href={commandPage(c.name)} onClick={() => chooseDays(3650)}>
                  {commandName(c)}
                </a>{' '}
                <span className="quiet">
                  {plural(c.times, 'run')}, {span(c.seconds)}
                </span>
              </li>
            ))}
          </Group>
          <Group title="Problems found in reviews" of={got.problems.of}>
            {got.problems.shown.map((p) => (
              <li key={p.id}>
                <a href={'#/t/' + p.ticket_id}>{p.ticket_id}</a> <Words text={near(p.summary, text)} />
              </li>
            ))}
          </Group>
        </div>
      )}
    </>
  )
}

function Group({ title, of, children }: { title: string; of: number; children: ReactNode[] }) {
  if (!of) return null
  return (
    <section>
      <h2>
        {title} <span className="quiet">{of > children.length ? `${children.length} of ${of}` : of}</span>
      </h2>
      <ul>{children}</ul>
    </section>
  )
}
