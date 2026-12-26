import { useState } from 'react'
import { ask, useData } from './data'
import { Waiting, Words } from './parts'
import type { Attempt, Cause, Finding, Story } from './types'
import { ago, causeWords, lasted, plural, stateTone, stateWords, toolWords, took, when } from './words'

function Problem({ finding: f, changed }: { finding: Finding; changed: () => void }) {
  const [error, setError] = useState(''), cut = f.summary.search(/(?<=\.)\s+(?=[A-Z`])/), topic = f.topic ?? f.name?.replaceAll('-', ' ')
  const choose = (cause: string) => ask('/api/labels', { method: 'PUT', headers: { 'content-type': 'application/json', 'x-dashboard': '1' }, body: JSON.stringify({ finding_id: f.id, cause: cause || null }) })
    .then(() => { setError(''); changed() }, (e: Error) => setError(e.message))
  return <li>
    {topic && <b className="topic">{topic}</b>}
    <span><Words text={cut < 0 ? f.summary : f.summary.slice(0, cut)} /></span>{cut >= 0 && <span className="quiet"><Words text={f.summary.slice(cut)} /></span>}
    <label className="cause">Reason <select value={f.cause ?? ''} onChange={e => choose(e.target.value)}>
      <option value="">{f.yours ? 'Use the suggestion' : 'Not decided'}</option>{(Object.keys(causeWords) as Cause[]).map(c => <option key={c} value={c}>{causeWords[c]}</option>)}</select>
      <span className="quiet">{f.yours ? 'set by you' : f.cause ? 'suggested by Claude' : ''}</span></label>
    {error && <p className="warn" role="alert">{error}</p>}
  </li>
}

const isVerdict = (a: Attempt) => a.role === 'review' && (a.outcome === 'approved' || a.outcome === 'changes needed')
const isBad = (a: Attempt) => a.outcome === 'changes needed' || a.outcome === 'failed' || a.outcome === 'blocked'
const worthShowing = (a: Attempt) => a.outcome && !['skipped', 'passed', 'handed over'].includes(a.outcome)

function Turn({ a, number, changed }: { a: Attempt; number: number; changed: () => void }) {
  const title = isVerdict(a) ? `Review ${number}: ${isBad(a) ? 'sent back' : 'approved'}` : a.role === 'check' ? 'Automatic checks failed' : a.role === 'build' ? 'The builder was blocked' : 'Review without a clear verdict'
  return <li className={isBad(a) ? 'bad' : a.outcome === 'approved' ? 'good' : ''} id={isVerdict(a) ? 'review-' + number : undefined} tabIndex={-1}>
    <h3>{title}</h3><p className="by">{when(a.ended_at ?? a.started_at, a.day_only)}, {a.actor ?? 'unknown'}{a.round ? `, round ${a.round}` : ''}{took(a)}</p>
    {(a.findings.length > 0 || a.failed.length > 0) && <ul>{a.findings.map(f => <Problem key={f.id} finding={f} changed={changed} />)}
      {a.failed.map(c => <li key={c.suite}>{c.suite.replace('tools/', '')}: {c.reason ?? 'failed'}</li>)}</ul>}
  </li>
}

export function StoryPage({ id }: { id: string }) {
  const { data, error, again } = useData<Story>('/api/tickets/' + encodeURIComponent(id))
  if (!data) return <Waiting error={error} />
  const { ticket: t, attempts, commits, repeats, tokens } = data, reviews = attempts.filter(isVerdict), back = reviews.filter(isBad).length
  const unknown = attempts.filter(a => !a.outcome && a.id !== t.running_id).length, first = commits[0], merges = commits.filter(c => c.is_merge), merged = merges.at(-1)
  const events = [...attempts.filter(worthShowing).map(a => ({ at: a.ended_at ?? a.started_at ?? '', item: <Turn key={a.id} a={a} number={reviews.indexOf(a) + 1} changed={again} /> })),
    ...(first ? [{ at: first.at, item: <li key="first"><h3>Work first recorded</h3><p className="by">{when(first.at)}, {first.subject}</p></li> }] : []),
    ...merges.map(c => ({ at: c.at, item: <li key={c.sha} className="good"><h3>Merged</h3><p className="by">{when(c.at)}, {c.sha}</p></li> }))].sort((x, y) => Date.parse(x.at) - Date.parse(y.at))
  const jump = (n: number) => { const to = document.getElementById('review-' + n); to?.scrollIntoView({ block: 'center' }); to?.focus({ preventScroll: true }) }
  return <>
    {error && <Waiting error={error} />}
    <p className="quiet">{t.id}, built by {t.assigned ?? 'nobody yet'}, reviewed by {t.reviewer ?? 'nobody yet'}</p>
    <h1>{t.title}</h1>
    <p className="big"><span className={'tag ' + (stateTone[t.state] ?? '')}>{stateWords[t.state]}</span> {reviews.length ? `Reviewed ${plural(reviews.length, 'time')}, ${back ? 'sent back ' + plural(back, 'time') : 'never sent back'}.` : 'No review result is recorded.'}
      {merged && first && ` First recorded ${when(first.at)}, merged ${when(merged.at)}.`}</p>
    {t.state === 'running' && <p>A {t.running_role} by {t.running_actor ?? 'an agent'} started {ago(t.running_since)} and has not answered yet.</p>}
    {t.state === 'quiet' && t.last_seen && <p className="warn">Nothing has happened here for {lasted(t.last_seen)}. It may be forgotten.</p>}
    {reviews.length > 1 && <ol className="strip" aria-label="Go to a review">{reviews.map((r, i) => <li key={r.id}>
      <button type="button" className={isBad(r) ? 'bad' : 'good'} aria-label={`Review ${i + 1}, ${isBad(r) ? 'sent back' : 'approved'}`} onClick={() => jump(i + 1)}>{i + 1} {isBad(r) ? '↩' : '✓'}</button></li>)}</ol>}
    {repeats.length > 0 && <section className="note"><h2>The same problem came back</h2>{repeats.map(r => <p key={r.topic}><b>{r.topic}</b>, in {r.reviews} of {plural(reviews.length, 'review')}</p>)}
      <p className="quiet">When this happens, check whether the ticket asks for something impossible or too broad.</p></section>}
    <h2>What happened</h2>
    {events.length ? <ol className="line">{events.map(e => e.item)}</ol> : <p>Nothing is recorded yet.</p>}
    {unknown > 0 && <p className="quiet">{plural(unknown, 'more turn')} started, but the records do not say how {unknown === 1 ? 'it' : 'they'} ended.</p>}
    <h2>Tokens</h2>
    {tokens.length ? <div className="scroll"><table><thead><tr>{['Work', 'Sessions', 'New input', 'Reused input', 'Output'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{tokens.map(u => <tr key={u.tool + u.work}><td>{toolWords[u.tool]}, {u.work === 'unknown' ? 'kind unknown' : u.work}</td>{[u.sessions, u.new_input, u.reused_input, u.output].map((n, i) => <td key={i}>{n.toLocaleString()}</td>)}</tr>)}</tbody></table></div> : <p>No session could be matched to this ticket.</p>}
    <p className="quiet">Only sessions that clearly belong to this ticket are counted. Coordination shared between tickets is on the <a href="#/costs">Costs</a> page.</p>
    {commits.length > 0 && <details><summary>{plural(commits.length, 'commit')}</summary><ul>{commits.map(c => <li key={c.sha}>{when(c.at)}, {c.subject} <span className="quiet">{c.sha}</span></li>)}</ul></details>}
  </>
}
