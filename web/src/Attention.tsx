import { useState } from 'react'
import { put } from './data'
import type { Alert } from './types'
import { ago, compact, plural, shortDay, toolWords } from './words'

const Ticket = ({ id }: { id: string }) => <a href={'#/t/' + id}>{id}</a>

function words(a: Alert) {
  const id = a.about ?? ''
  switch (a.kind) {
    case 'owner': return { what: <><Ticket id={id} /> is waiting for you</>, why: a.title }
    case 'loop': return { what: <><Ticket id={id} /> was sent back {plural(a.level, 'time')}</>, why: `${a.detail ? `“${a.detail}” came back in ${a.amount} of those reviews. ` : ''}Change the approach or the ticket before another round.` }
    case 'unmerged': return { what: <><Ticket id={id} /> is approved but not merged</>, why: `Approved ${ago(a.at)}. ${a.title}` }
    case 'slow': return { what: <>A {a.detail} of <Ticket id={id} /> is taking long</>, why: `It started ${ago(a.at)}. Usually it takes ${plural(a.amount ?? 0, 'minute')}. It may have stopped.` }
    case 'check': return { what: <>{id} failed {plural(a.level, 'time')} this week</>, why: `In ${plural(a.amount ?? 0, 'ticket')}, last ${ago(a.at)}.${a.detail === 'timeout' ? ' Each time it ran out of time, which often means a busy computer.' : ''}` }
    case 'conversation': return { what: <>One {toolWords[a.title as 'codex' | 'claude']} conversation read {compact(a.amount ?? 0)} tokens this week</>, why: `It started on ${shortDay(a.detail ?? '')} and is over a quarter of all input. All of it is read again at every step, so a fresh conversation costs less.` }
    case 'quiet': return { what: <>{plural(a.level, 'unfinished ticket')} went quiet</>, why: <>Finish or set aside: {(a.title ?? '').split(', ').map((t, i) => <span key={t}>{i > 0 && ', '}<Ticket id={t} /></span>)}</> }
  }
}

export function Attention({ alerts, hidden, changed }: { alerts: Alert[]; hidden: number; changed: () => void }) {
  const [error, setError] = useState(''), run = (doing: Promise<unknown>) => doing.then(() => { setError(''); changed() }, (e: Error) => setError(e.message))
  return <section className="attention" aria-labelledby="attention">
    <h2 id="attention">Needs attention</h2>
    {alerts.length ? <ul>{alerts.map(a => { const { what, why } = words(a); return <li key={a.key} className={'is-' + a.kind}>
      <div><h3>{what}</h3><p>{why}</p></div>
      <button type="button" className="plain" onClick={() => run(put('/api/hidden', { key: a.key, level: a.level }))}>Hide<span className="unseen"> “{a.about ?? a.kind}”</span> until it gets worse</button></li> })}</ul>
      : <p>Nothing right now. Tickets that go round in circles, wait for you or are forgotten show up here.</p>}
    {hidden > 0 && <p className="quiet">You hid {plural(hidden, 'alert')}. <button type="button" className="plain" onClick={() => run(put('/api/hidden', undefined, 'DELETE'))}>Show {hidden === 1 ? 'it' : 'them'} again</button></p>}
    {error && <p className="warn" role="alert">{error}</p>}
  </section>
}
