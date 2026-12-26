import { Attention } from './Attention'
import { Rows } from './parts'
import type { Now, State, Ticket } from './types'
import { ago, jobOf, plural, toolWords } from './words'

const Group = ({ title, hint, tickets }: { title: string; hint?: string; tickets: Ticket[] }) =>
  tickets.length > 0 && <section><h2>{title} {hint && <small>{hint}</small>}</h2><Rows tickets={tickets} /></section>

const Folded = ({ title, tickets }: { title: string; tickets: Ticket[] }) => tickets.length > 0 && <details><summary>{title} <small>{plural(tickets.length, 'ticket')}</small></summary><Rows tickets={tickets} /></details>

export function NowPage({ data, again }: { data: Now; again: () => void }) {
  const by = (...states: State[]) => data.tickets.filter(t => states.includes(t.state)), { note } = data
  const running = by('running'), active = by('sent back', 'in progress', 'waiting for review', 'blocked'), weekAgo = Date.now() - 7 * 864e5
  const done = by('done').filter(t => Date.parse(t.merged_at ?? t.last_seen ?? '') > weekAgo)
  const waiting = /\bowner\b/i.test(note.Blockers ?? '')
  return <>
    <h1>{data.agents.length ? `${plural(data.agents.length, 'agent')} at work` : 'No agent is at work right now'}</h1>
    <p className="big">Tickets: {running.length} running, {active.length} under way, {by('quiet').length} gone quiet, {by('needs you').length} waiting for you.</p>
    <div className="desk">
      <div>
        <Attention alerts={data.attention} hidden={data.hidden} changed={again} />
        <Group title="Needs you or a merge" tickets={by('needs you', 'approved').filter(t => !data.attention.some(a => a.about === t.id))} />
        <Group title="Running" hint="an agent started and has not answered yet" tickets={running} />
        <Group title="Under way" hint="active in the last three days" tickets={active} />
        <Group title="Done this week" hint={plural(done.length, 'ticket')} tickets={done.slice(0, 8)} />
        {done.length > 8 && <p><a href="#/all">See every ticket</a></p>}
        <Folded title="Quiet for over three days" tickets={by('quiet')} />
        <Folded title="Set aside" tickets={by('set aside')} />
        <Folded title="Not started" tickets={by('not started')} />
      </div>
      <aside>
        {data.agents.length > 0 && <section><h2>At work</h2><ul className="agents">{data.agents.map((a, i) => <li key={i}><i className={'dot ' + a.tool} /><b>{toolWords[a.tool]}{a.agent !== a.tool && `, ${a.agent}`}</b> {jobOf(a.work, a.ticket_id)} {a.ticket_id && <a href={'#/t/' + a.ticket_id}>{a.ticket_id}</a>}
          <span className="quiet">Last active {ago(a.last_active)}</span></li>)}</ul></section>}
        {(note.Blockers || note.Status) && <section className={waiting ? 'note you' : 'note'}>
          <h2>{waiting ? 'Codex may be waiting on you' : 'Codex’s latest note'}</h2>
          {note.Blockers && <p>{note.Blockers}</p>}{note.Status && <p>{note.Status}</p>}
          <p className="quiet">{note.Wave && note.Wave + '. '}From STATE.md, changed {ago(data.note_at)}.</p></section>}
      </aside>
    </div>
  </>
}
