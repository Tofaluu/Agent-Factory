import { useState } from 'react'
import { useData } from './data'
import { Copy } from './Attention'
import { explain } from './messages'
import { Legend, Problem, Stacks, Waiting, Words } from './parts'
import type { Attempt, Kind, Story } from './types'
import {
  ago,
  compact,
  isFile,
  shortTopic,
  kindWords,
  lasted,
  money,
  percent,
  plural,
  span,
  stateTone,
  stateWords,
  toolWords,
  took,
  upper,
  when,
} from './words'

const isVerdict = (a: Attempt) =>
  a.role === 'review' && (a.outcome === 'approved' || a.outcome === 'changes needed')
const isBad = (a: Attempt) =>
  a.outcome === 'changes needed' || a.outcome === 'failed' || a.outcome === 'blocked'
const worthShowing = (a: Attempt) => a.outcome && !['skipped', 'passed', 'handed over'].includes(a.outcome)

function Turn({ a, number, changed }: { a: Attempt; number: number; changed: () => void }) {
  const [open, setOpen] = useState(false),
    title = isVerdict(a)
      ? `Review ${number}: ${isBad(a) ? 'sent back' : 'approved'}`
      : a.role === 'check'
        ? 'Automatic checks failed'
        : a.role === 'build'
          ? 'The builder was blocked'
          : 'Review without a clear verdict'
  return (
    <li
      className={isBad(a) ? 'bad' : a.outcome === 'approved' ? 'good' : ''}
      id={isVerdict(a) ? 'review-' + number : undefined}
      tabIndex={-1}
    >
      <h3>{title}</h3>
      <p className="by">
        {when(a.ended_at ?? a.started_at, a.day_only)}
        {took(a)}
      </p>
      {a.findings.length > 0 && !open && (
        <p className="topics">
          <button type="button" className="plain" aria-expanded={false} onClick={() => setOpen(true)}>
            {[
              ...new Set(
                a.findings.map(
                  (f) =>
                    (f.topic && shortTopic(f.topic)) ??
                    f.name?.replaceAll('-', ' ') ??
                    f.summary.slice(0, 60),
                ),
              ),
            ].join(', ')}
          </button>
        </p>
      )}
      {((open && a.findings.length > 0) || a.failed.length > 0) && (
        <ul>
          {open && a.findings.map((f) => <Problem key={f.id} finding={f} changed={changed} />)}
          {a.failed.map((c) => (
            <li key={c.suite}>
              {c.suite.replace('tools/', '')}: {c.reason ?? 'failed'}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

export function StoryPage({ id }: { id: string }) {
  const { data, error, again } = useData<Story>('/api/tickets/' + encodeURIComponent(id))
  if (!data) return <Waiting error={error} />
  const { ticket: t, attempts, commits, repeats, tokens, time, cost } = data,
    spent = time.reduce((n, x) => n + x.seconds, 0),
    read = tokens.reduce((n, x) => n + x.new_input, 0),
    inReviews = tokens.reduce((n, x) => n + (x.work === 'review' ? x.new_input : 0), 0),
    reviews = attempts.filter(isVerdict),
    back = reviews.filter(isBad).length
  const unknown = attempts.filter((a) => !a.outcome && a.id !== t.running_id).length,
    first = commits[0],
    merges = commits.filter((c) => c.is_merge),
    merged = merges.at(-1)
  const events = [
    ...attempts.filter(worthShowing).map((a) => ({
      at: a.ended_at ?? a.started_at ?? '',
      item: <Turn key={a.id} a={a} number={reviews.indexOf(a) + 1} changed={again} />,
    })),
    ...(t.only_commits
      ? commits.map((c) => ({
          at: c.at,
          item: (
            <li key={c.sha} className="good">
              <h3>Committed</h3>
              <p className="by">
                {when(c.at)}, {c.subject}
              </p>
            </li>
          ),
        }))
      : []),
    ...(first && !t.only_commits
      ? [
          {
            at: first.at,
            item: (
              <li key="first">
                <h3>Work first recorded</h3>
                <p className="by">
                  {when(first.at)}, {first.subject}
                </p>
              </li>
            ),
          },
        ]
      : []),
    ...merges.map((c) => ({
      at: c.at,
      item: (
        <li key={c.sha} className="good">
          <h3>Merged</h3>
          <p className="by">
            {when(c.at)}, {c.sha}
          </p>
        </li>
      ),
    })),
  ].sort((x, y) => Date.parse(x.at) - Date.parse(y.at))
  const dollars = tokens.reduce((n, u) => n + u.dollars, 0)
  const count = new Map<string, number>()
  for (const who of reviews.flatMap((r) => r.actor?.split(', ') ?? []))
    count.set(who, (count.get(who) ?? 0) + 1)
  const by = [...count].sort((x, y) => y[1] - x[1]) // who really reviewed, which is not always who was asked
  const jump = (n: number) => {
    const to = document.getElementById('review-' + n)
    to?.scrollIntoView({ block: 'center' })
    to?.focus({ preventScroll: true })
  }
  return (
    <>
      {error && <Waiting error={error} />}
      <p className="quiet">
        {t.only_commits ? (
          t.id + (t.assigned ? ', built by ' + t.assigned : '')
        ) : (
          <>
            {t.id}, built by {t.assigned?.replace(/^-$/, '') || 'nobody yet'}, reviewed by{' '}
            {by.length
              ? by.map(([name, n]) => (by.length > 1 ? `${name} (${n})` : name)).join(', ')
              : t.reviewer?.replace(/^-$/, '') || 'nobody yet'}
          </>
        )}
        {t.link && (
          <>
            . <a href={t.link}>Open on GitHub</a>
          </>
        )}
      </p>
      <h1>{t.title}</h1>
      <p className="big">
        <span className={'tag ' + (stateTone[t.state] ?? '')}>{stateWords[t.state]}</span>{' '}
        {reviews.length
          ? `Reviewed ${plural(reviews.length, 'time')}, ${back ? 'sent back ' + plural(back, 'time') : 'never sent back'}.`
          : inReviews > 0
            ? 'Reviewed, but the result is not recorded.'
            : t.only_commits
              ? 'It has no ticket file, so only its commits are known.'
              : 'No review result is recorded.'}
        {merged && first && ` First recorded ${when(first.at)}, merged ${when(merged.at)}.`}
      </p>
      {t.about && (
        <p className="goal">
          <Words text={t.about} />
        </p>
      )}
      {t.state === 'needs you' ? (
        <section className="note you">
          <h2>What it needs from you</h2>
          <p>{t.waits ? <Words text={upper(t.waits)} /> : 'The ticket does not say. Ask the agent.'}</p>
          <Copy {...explain(t)} />
        </section>
      ) : (
        t.waits &&
        t.state !== 'done' && (
          <p>
            <b>Why it stands still:</b> <Words text={t.waits} />
          </p>
        )
      )}
      {t.state === 'running' && (
        <p>
          A {t.running_role} by {t.running_actor ?? 'an agent'} started {ago(t.running_since)} and has not
          answered yet.
        </p>
      )}
      {t.state === 'quiet' && t.last_seen && (
        <p className="warn">Nothing has happened here for {lasted(t.last_seen)}. It may be forgotten.</p>
      )}
      {reviews.length > 1 && (
        <ol className="strip" aria-label="Go to a review">
          {reviews.map((r, i) => (
            <li key={r.id}>
              <button
                type="button"
                className={isBad(r) ? 'bad' : 'good'}
                aria-label={`Review ${i + 1}, ${isBad(r) ? 'sent back' : 'approved'}`}
                onClick={() => jump(i + 1)}
              >
                {i + 1}
                <svg viewBox="0 0 16 16" aria-hidden="true">
                  <path
                    d={isBad(r) ? 'M6 3 2.5 6.5 6 10M3 6.5h6.5a4 4 0 0 1 0 8H7' : 'm3 8.5 3.5 3.5L13 4.5'}
                  />
                </svg>
              </button>
            </li>
          ))}
        </ol>
      )}
      {repeats.length > 0 && (
        <section className="note">
          <h2>
            {isFile(repeats[0]?.topic ?? '') ? 'The same files came back' : 'The same problem came back'}
          </h2>
          {repeats.slice(0, 4).map((r) => (
            <p key={r.topic}>
              <b>{r.topic}</b>, in {r.reviews} of {plural(reviews.length, 'review')}
            </p>
          ))}
        </section>
      )}
      {(spent > 0 || read > 0) && (
        <section>
          <h2 className="with">
            What it took{' '}
            {spent > 0 && <Legend of={time.map((x) => ['k-' + x.kind, kindWords[x.kind as Kind]])} />}
          </h2>
          {cost && <p>{cost}</p>}
          <Stacks
            rows={[
              ...(spent
                ? [
                    {
                      key: 'time',
                      label: 'Time',
                      text: span(spent),
                      parts: time.map((x) => ({
                        name: kindWords[x.kind as Kind],
                        tone: 'k-' + x.kind,
                        size: x.seconds / spent,
                        text: span(x.seconds),
                      })),
                    },
                  ]
                : []),
            ]}
          />
          {read > 0 && (
            <p>
              {dollars > 0 && <b>{money(dollars)} at API prices. </b>}
              {compact(read)} new tokens{inReviews > 0 && `, ${percent(inReviews, read)} of them in reviews`}
            </p>
          )}
        </section>
      )}
      <h2>What happened</h2>
      {events.length ? (
        <ol className="line">{events.map((e) => e.item)}</ol>
      ) : (
        <p>Nothing is recorded yet.</p>
      )}
      {unknown > 0 && (
        <p className="quiet">
          {plural(unknown, 'more turn')} started, but the records do not say how{' '}
          {unknown === 1 ? 'it' : 'they'} ended.
        </p>
      )}
      {tokens.length > 0 && (
        <details>
          <summary>Tokens by kind of work</summary>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {['Work', 'Sessions', 'New input', 'Reused input', 'Output'].map((h) => (
                    <th key={h} scope="col">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tokens.map((u) => (
                  <tr key={u.tool + u.work}>
                    <td>
                      {toolWords[u.tool]},{' '}
                      {{ unknown: 'helping', coordinate: 'main conversation, its part for this ticket' }[
                        u.work
                      ] ?? u.work}
                    </td>
                    {[u.sessions, u.new_input, u.reused_input, u.output].map((n, i) => (
                      <td key={i}>{n.toLocaleString()}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {commits.length > 0 && (
        <details>
          <summary>{plural(commits.length, 'commit')}</summary>
          <ul>
            {commits.map((c) => (
              <li key={c.sha}>
                {when(c.at)}, {c.subject} <span className="quiet">{c.sha}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  )
}
