import { useState } from 'react'
import { put } from './data'
import type { Limit, Now } from './types'
import { ago, jobOf, shortDay, toolWords } from './words'

const windowWords = (minutes: number) => (minutes === 10080 ? 'this week' : minutes % 1440 ? `these ${Math.round(minutes / 60)} hours` : `these ${minutes / 1440} days`)
const moment = (iso: string) => { const d = new Date(iso); return d.toLocaleString(undefined, Math.abs(d.getTime() - Date.now()) < 20 * 36e5 ? { hour: 'numeric', minute: '2-digit' } : { weekday: 'long', hour: 'numeric' }) }

function Usage({ limit: l }: { limit: Limit }) {
  const tool = toolWords[l.tool], over = Date.parse(l.resets_at) < Date.now()
  if (l.tool === 'claude') return over ? <li><b>Claude</b><p className="quiet">It writes down only when it runs out. Last time: {shortDay(l.seen)}.</p></li>
    : <li><b>Claude</b> has none left<p className="quiet">It goes on {moment(l.resets_at)}.</p></li>
  if (over) return <li><b>{tool}</b><p className="quiet">Its limit was reset {ago(l.resets_at)}. The new one shows after its next step.</p></li>
  const left = Math.max(0, Math.round(100 - l.used)), early = l.runs_out && Date.parse(l.runs_out) < Date.parse(l.resets_at)
  return <li><b>{tool}</b> has {left}% left {windowWords(l.minutes)}
    <progress max={100} value={left} aria-label={`${tool}: usage left`} className={left <= 20 ? 'low' : undefined} />
    <p className="quiet">Resets {moment(l.resets_at)}.{early ? ` At the pace of the last day it runs out ${moment(l.runs_out!)}.` : l.runs_out ? ' At the pace of the last day it lasts until then.' : ''}</p></li>
}

const turnWords = { working: 'is working', yours: 'waits for your next message', silent: 'went silent in the middle of a turn' }

export function Side({ data, again }: { data: Now; again: () => void }) {
  const { note, limits } = data, waiting = /\bowner\b/i.test(note.Blockers ?? ''), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const notify = (on: boolean) => { setBusy(true); put('/api/notify', { on }).then(() => { setError(''); again() }, () => setError('Windows did not show a notification. Check Settings, System, Notifications.')).finally(() => setBusy(false)) }
  return <aside>
    {data.turns.length + data.agents.length > 0 && <section><h2>Agents</h2><ul className="agents">
      {data.turns.map(t => <li key={t.id} className={'is-' + t.state}><i className={'dot ' + t.tool} /><b>{toolWords[t.tool]}</b> {turnWords[t.state]}
        <span className="quiet">Last active {ago(t.last_active)}{t.state === 'silent' && '. It may be in a long step, or stopped'}</span></li>)}
      {data.agents.map((a, i) => <li key={i}><i className={'dot ' + a.tool} /><b>{toolWords[a.tool]}{a.agent !== a.tool && `, ${a.agent}`}</b> {jobOf(a.work, a.ticket_id)} {a.ticket_id && <a href={'#/t/' + a.ticket_id}>{a.ticket_id}</a>}
        <span className="quiet">{a.folder && `In ${a.folder}. `}Last active {ago(a.last_active)}</span></li>)}</ul>
      {data.notify !== null && <p className="quiet"><button type="button" className="plain" disabled={busy} onClick={() => notify(!data.notify)}>{data.notify ? 'Turn notifications off' : 'Notify me when it is my turn'}</button></p>}
      {error && <p className="warn" role="alert">{error}</p>}</section>}
    {limits.length > 0 && <section><h2>Usage left</h2><ul className="agents">{limits.filter(l => l.tool !== 'claude' || l === limits.filter(x => x.tool === 'claude').sort((a, b) => b.seen.localeCompare(a.seen))[0]).map(l => <Usage key={l.tool + l.minutes} limit={l} />)}</ul></section>}
    {(note.Blockers || note.Status) && <section className={waiting ? 'note you' : 'note'}>
      <h2>{waiting ? 'Codex may be waiting on you' : 'Codex’s latest note'}</h2>
      {note.Blockers && <p>{note.Blockers}</p>}{note.Status && <p>{note.Status}</p>}
      <p className="quiet">{note.Wave && note.Wave + '. '}From STATE.md, changed {ago(data.note_at)}.</p></section>}
  </aside>
}
