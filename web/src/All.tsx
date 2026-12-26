import { useState } from 'react'
import { Rows } from './parts'
import type { State, Ticket } from './types'
import { plural, stateWords } from './words'

let kept: { text: string; state: State | '' } = { text: '', state: '' }          // still there after opening a ticket and going back

export function AllPage({ tickets }: { tickets: Ticket[] }) {
  const [find, setFind] = useState(kept), change = (part: Partial<typeof kept>) => setFind(kept = { ...find, ...part })
  const text = find.text.trim().toLowerCase(), hits = tickets.filter(t => (!find.state || t.state === find.state) && `${t.id} ${t.title}`.toLowerCase().includes(text))
  const states = (Object.keys(stateWords) as State[]).filter(s => tickets.some(t => t.state === s))
  return <>
    <h1>All tickets</h1>
    <div className="filters">
      <label>Number or title<input type="search" autoComplete="off" value={find.text} onChange={e => change({ text: e.target.value })} /></label>
      <label>State<select value={find.state} onChange={e => change({ state: e.target.value as State | '' })}><option value="">Any</option>{states.map(s => <option key={s} value={s}>{stateWords[s]}</option>)}</select></label>
    </div>
    <p className="quiet" role="status">{plural(hits.length, 'ticket')}</p>
    <Rows tickets={hits} />
  </>
}
