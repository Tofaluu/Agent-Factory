import { useData } from './data'
import { Bars, Waiting } from './parts'
import type { Patterns } from './types'
import { causeWords, percent, plural, shortDay } from './words'

export function PatternsPage() {
  const { data, error } = useData<Patterns>('/api/patterns')
  if (!data) return <Waiting error={error} />
  const { weeks, rounds, causes, repeats, builders, checks, gaps } = data, gap = gaps[0], sum = (n: number[]) => n.reduce((a, b) => a + b, 0)
  const tickets = sum(weeks.map(w => w.tickets)), atOnce = sum(weeks.map(w => w.at_once)), decided = causes.filter(c => c.cause !== 'none'), open = causes.find(c => c.cause === 'none')?.findings ?? 0
  const topics = [...new Set(repeats.map(r => r.topic))].map(topic => ({ topic, on: repeats.filter(r => r.topic === topic) }))
  const shared = topics.filter(t => t.on.length > 1).sort((a, b) => b.on.length - a.on.length), single = topics.filter(t => t.on.length === 1).flatMap(t => t.on)
  return <>
    {error && <Waiting error={error} />}
    <h1>{percent(atOnce, tickets)} of tickets pass their first review</h1>
    <p className="big">{atOnce} of {tickets} reviewed tickets were approved at once. The others were sent back at least one time.</p>
    <div className="two">
      <section><h2>Approved at once, by week</h2><p className="quiet">Weeks start on Monday and count tickets by their first review.</p>
        <Bars rows={weeks.map(w => ({ key: w.week, label: shortDay(w.week), size: w.at_once / w.tickets, text: `${percent(w.at_once, w.tickets)} of ${w.tickets}` }))} /></section>
      <section><h2>Reviews until done</h2><p className="quiet">Finished tickets with a recorded approval, by how many reviews they needed.{gap && ` ${plural(gap.done_without_approval, 'other finished ticket')} have none on record.`}</p>
        <Bars rows={rounds.map(r => ({ key: String(r.reviews), label: r.reviews === 6 ? '6 or more' : plural(r.reviews, 'review'), size: r.tickets, text: plural(r.tickets, 'ticket') }))} /></section>
    </div>
    <h2>Why work was sent back</h2>
    <p className="quiet">Claude suggested most of these reasons from the review’s words. You can correct them on a ticket’s page, and your choice counts.</p>
    <Bars rows={decided.map(c => ({ key: c.cause, label: causeWords[c.cause as keyof typeof causeWords], size: c.findings, text: `${plural(c.findings, 'finding')} in ${plural(c.tickets, 'ticket')}` }))} />
    {gap && gap.reviews_in_prose > 0 && <p className="quiet">{plural(gap.reviews_in_prose, 'more review')} sent work back in running text without a list. Read those on the ticket’s own file.</p>}
    {open > 0 && <p><a href="#/reasons">Choose a reason for {plural(open, 'finding')}</a></p>}
    <h2>Problems that kept coming back</h2>
    <p className="quiet">The same problem in three or more reviews of one ticket. Often the ticket itself needs changing.</p>
    {shared.map(s => <p key={s.topic} className="big"><b>“{s.topic}” kept coming back on {s.on.length} tickets.</b> One rule for every ticket would help more than fixing each: {s.on.map((r, i) => <span key={r.id}>{i > 0 && ', '}<a className="whole" href={'#/t/' + r.id}>{r.id}</a></span>)}.</p>)}
    {single.length ? <ul className="rows plain">{single.map(r => <li key={r.id + r.topic}><a href={'#/t/' + r.id}><b>{r.id}</b><span>{r.topic}<small>{r.title}</small></span><span className="when">{r.reviews} of {plural(r.of_reviews, 'review')}</span></a></li>)}</ul> : !shared.length && <p>None.</p>}
    <div className="two">
      <section><h2>First reviews, by builder</h2><p className="quiet">Builders get different tickets, so this is not a fair contest.</p>
        <Bars rows={builders.map(b => ({ key: b.builder, label: b.builder, size: b.at_once / b.tickets, text: `${percent(b.at_once, b.tickets)} of ${b.tickets}` }))} /></section>
      <section><h2>Checks that failed most</h2><p className="quiet">A timeout often means a busy computer, not broken work.</p>
        <Bars rows={checks.slice(0, 8).map(c => ({ key: c.suite, label: c.suite, size: c.failures, text: `${c.failures} of ${c.runs} runs${c.timeouts ? `, ${plural(c.timeouts, 'timeout')}` : ''}` }))} /></section>
    </div>
  </>
}
