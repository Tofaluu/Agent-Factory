import { Attention } from './Attention'
import { Rows } from './parts'
import { Side } from './Side'
import type { Now, State, Ticket } from './types'
import { ago, plural, toolWords } from './words'

const Group = ({ title, hint, tickets }: { title: string; hint?: string; tickets: Ticket[] }) =>
  tickets.length > 0 && <section><h2>{title} {hint && <small>{hint}</small>}</h2><Rows tickets={tickets} /></section>

const Folded = ({ title, tickets }: { title: string; tickets: Ticket[] }) => tickets.length > 0 && <details><summary>{title} <small>{plural(tickets.length, 'ticket')}</small></summary><Rows tickets={tickets} /></details>

export function NowPage({ data, again }: { data: Now; again: () => void }) {
  const by = (...states: State[]) => data.tickets.filter(t => states.includes(t.state)), atWork = data.agents.length + data.turns.filter(t => t.state === 'working').length, yours = data.turns.filter(t => t.state === 'yours')
  const running = by('running'), active = by('sent back', 'in progress', 'waiting for review', 'blocked'), weekAgo = Date.now() - 7 * 864e5
  const done = by('done').filter(t => Date.parse(t.merged_at ?? t.last_seen ?? '') > weekAgo)
  return <>
    <h1>{atWork ? `${plural(atWork, 'agent')} at work` : 'No agent is at work right now'}{yours.length > 0 && `, ${yours.map(t => toolWords[t.tool]).join(' and ')} ${yours.length > 1 ? 'wait' : 'waits'} for you`}</h1>
    <p className="big">Tickets: {running.length} running, {active.length} under way, {by('quiet').length} gone quiet, {by('needs you').length} waiting for you.</p>
    <div className="desk">
      <div>
        <Attention alerts={data.attention} tickets={data.tickets} hidden={data.hidden} changed={again} />
        <Group title="Needs you or a merge" tickets={by('needs you', 'approved').filter(t => !data.attention.some(a => a.about === t.id))} />
        <Group title="Running" hint="an agent started and has not answered yet" tickets={running} />
        <Group title="Under way" hint="active in the last three days" tickets={active} />
        {data.untracked.length > 0 && <section><h2>Under way without a ticket <small>active in the last day</small></h2><ul className="rows loose">{data.untracked.map(u =>
          <li key={u.name}><a href="#/costs"><span><b>{u.name}</b> {plural(u.helpers, 'helper')}<small>{u.agents.join(', ')}{u.helpers > u.agents.length && ' and more'}</small></span><span className="when">{ago(u.last_active)}</span></a></li>)}</ul></section>}
        <Group title="Done this week" hint={plural(done.length, 'ticket')} tickets={done.slice(0, 8)} />
        {done.length > 8 && <p><a href="#/all">See every ticket</a></p>}
        <Folded title="Quiet for over three days" tickets={by('quiet')} />
        <Folded title="Set aside" tickets={by('set aside')} />
        <Folded title="Not started" tickets={by('not started')} />
      </div>
      <Side data={data} again={again} />
    </div>
  </>
}
