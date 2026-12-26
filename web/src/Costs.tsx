import { useState } from 'react'
import { useData } from './data'
import { Bars, Columns, Waiting, type Column } from './parts'
import type { Costs } from './types'
import { compact, percent, plural, shortDay, toolWords } from './words'

function byDay(days: Costs['days']): Column[] {
  const first = days[0]?.day, last = days.at(-1)?.day, out: Column[] = []
  if (!first || !last) return out
  for (const d = new Date(first + 'T12:00Z'); d.toISOString().slice(0, 10) <= last; d.setUTCDate(d.getUTCDate() + 1)) {
    const day = d.toISOString().slice(0, 10), used = (tool: string) => days.find(x => x.day === day && x.tool === tool)?.new_input ?? 0
    out.push({ key: day, label: shortDay(day), parts: [{ name: 'Codex', tone: 'codex', size: used('codex') }, { name: 'Claude', tone: 'claude', size: used('claude') }] })
  }
  return out
}

export function CostsPage() {
  const [days, setDays] = useState(30), { data, error } = useData<Costs>('/api/costs?days=' + days)
  const pick = <div className="filters"><label>Time<select value={days} onChange={e => setDays(Number(e.target.value))}><option value={1}>Today</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={3650}>Everything</option></select></label></div>
  if (!data) return <><h1>Tokens</h1>{pick}<Waiting error={error} /></>
  const { work, tickets, folders, sessions } = data, total = (key: 'new_input' | 'reused_input' | 'output') => work.reduce((n, w) => n + w[key], 0)
  const all = total('new_input'), biggest = sessions[0], sizeOf = (s: { new_input: number; reused_input: number }) => s.new_input + s.reused_input
  return <>
    {error && <Waiting error={error} />}
    <h1>{compact(all)} new input tokens</h1>
    {pick}
    <p className="big">The agents also reused {compact(total('reused_input'))} tokens from earlier in their conversations, and wrote {compact(total('output'))}.</p>
    <p className="quiet">Reused input costs much less than new input, but it is not free. These are tokens, not dollars.</p>
    {biggest && sizeOf(biggest) > 0.25 * (all + total('reused_input')) && <section className="note"><h2>One conversation is {percent(sizeOf(biggest), all + total('reused_input'))} of all input</h2>
      <p>{toolWords[biggest.tool]}’s session from {shortDay(biggest.started_at)} read {compact(sizeOf(biggest))} tokens, nearly all of it reused. A long conversation is read again on every step, so starting a fresh one more often would lower this.</p></section>}
    <h2>New input by day</h2>
    {data.days.length ? <Columns columns={byDay(data.days)} format={compact} title="New input by day" /> : <p>No tokens are recorded for this time.</p>}
    <h2>What it went to</h2>
    <p className="quiet">A session belongs to the ticket whose folder its commands used. “Not connected” used no such folder, or several at once.</p>
    <Bars rows={work.map(w => ({ key: w.tool + w.work, label: <><i className={'dot ' + w.tool} />{toolWords[w.tool]}, {w.work}</>, size: w.new_input, tone: w.tool, text: `${compact(w.new_input)} in ${plural(w.sessions, 'session')}` }))} />
    <h2>Tickets that used the most</h2>
    <p className="quiet">A long conversation about several tickets is divided by the ticket it was working on at each step. That part is an estimate.</p>
    <div className="scroll"><table><thead><tr>{['Ticket', 'New input', 'Of that, reviews', 'Reviews', 'Reused input', 'Output'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{tickets.map(t => <tr key={t.id}><td><a href={'#/t/' + t.id}>{t.id}</a> {t.title}</td><td>{compact(t.new_input)}</td><td>{percent(t.review_input, t.new_input)}</td><td>{t.reviews}</td><td>{compact(t.reused_input)}</td><td>{compact(t.output)}</td></tr>)}</tbody></table></div>
    {folders.length > 0 && <><h2>Work without a ticket</h2>
      <p className="quiet">It had a folder of its own, but nobody wrote a ticket for it. So no review, reason or finish is on record.</p>
      <div className="scroll"><table><thead><tr>{['Folder', 'Sessions', 'New input', 'Reused input', 'Output'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{folders.map(f => <tr key={f.folder}><td>{f.folder}</td><td>{f.sessions}</td><td>{compact(f.new_input)}</td><td>{compact(f.reused_input)}</td><td>{compact(f.output)}</td></tr>)}</tbody></table></div></>}
    <h2>Longest conversations</h2>
    <div className="scroll"><table><thead><tr>{['Conversation', 'Days', 'New input', 'Reused input', 'Output'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{sessions.map(s => <tr key={s.id}><td>{toolWords[s.tool]}{s.agent !== s.tool && `, ${s.agent}`}{s.ticket_id && <>, <a href={'#/t/' + s.ticket_id}>{s.ticket_id}</a></>} <span className="quiet">{s.model}</span></td>
        <td>{shortDay(s.started_at)} to {shortDay(s.last_day)}</td><td>{compact(s.new_input)}</td><td>{compact(s.reused_input)}</td><td>{compact(s.output)}</td></tr>)}</tbody></table></div>
  </>
}
