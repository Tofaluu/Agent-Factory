import { useData } from '../data'
import { List } from '../Conclusions'
import { Bars, Stacks, Waiting } from '../parts'
import type { Cause, Patterns } from '../types'
import { causeWords, isFile, percent, plural, shortDay, shortTopic } from '../words'

/** What usually helps against each reason. */
const advice: Record<Cause, string> = {
  bug: 'Let the builder run the checks before each review.',
  missing_proof: 'Say in the ticket what proof is needed.',
  missing_test: 'List the tests in the ticket.',
  unclear_ticket: 'Have the ticket read before work starts.',
  regression: 'Run all tests after each fix.',
  environment: 'Fix the setup once, for every agent.',
  scope: 'Say in the ticket which files may change.',
  paperwork: 'Let a script write the records.',
}

const MANY = 100 // more than anybody would label by hand

const STOPPED = 7 // days without it, after which a problem is no advice any more

export function Reviews({ days }: { days: number }) {
  const { data, error } = useData<Patterns>('/api/patterns?days=' + days)
  if (!data) return <Waiting error={error} />
  const { weeks, rounds, causes, repeats, builders, checks } = data,
    sum = (n: number[]) => n.reduce((a, b) => a + b, 0),
    tickets = sum(weeks.map((w) => w.tickets)),
    atOnce = sum(weeks.map((w) => w.at_once)),
    open = causes.find((c) => c.cause === 'none')?.findings ?? 0
  const topics = [...new Set(repeats.map((r) => r.topic))]
    .map((topic) => {
      const on = repeats.filter((r) => r.topic === topic),
        last = on.reduce((a, r) => (r.last > a ? r.last : a), '')
      return { topic, on, last, stopped: Date.now() - Date.parse(last) > STOPPED * 86400000 }
    })
    .sort((a, b) => sum(b.on.map((r) => r.reviews)) - sum(a.on.map((r) => r.reviews)))
  const { unclear = 0, clear = 0 } = data.gaps[0] ?? {}
  if (!tickets && !unclear) return <h1>{days < 3650 ? 'No reviews in this time' : 'No reviews yet'}</h1>
  const reasons = causes.filter((c) => c.cause !== 'none').sort((a, b) => b.findings - a.findings),
    problems = sum(causes.map((c) => c.findings)),
    guessed = sum(causes.map((c) => c.guessed)),
    top = reasons[0],
    most = top && top.findings >= 3 && 10 * top.findings >= problems ? top : undefined, // less says nothing about the rest
    widest = [...topics].sort((a, b) => Number(a.stopped) - Number(b.stopped) || b.on.length - a.on.length)[0]
  return (
    <>
      <h1>
        {unclear > clear
          ? `${unclear} of ${unclear + clear} reviews have no clear result`
          : `${percent(atOnce, tickets)} of ${plural(tickets, 'ticket')} passed the first review`}
      </h1>
      {unclear > 0 && unclear <= clear && (
        <p className="quiet">{plural(unclear, 'review')} without a clear result not counted.</p>
      )}
      <List
        of={[
          widest && {
            key: 'topic',
            what:
              widest.on.length > 1
                ? `“${shortTopic(widest.topic)}” kept coming back on ${widest.on.length} tickets`
                : `“${shortTopic(widest.topic)}” came back in ${widest.on[0]!.reviews} of ${widest.on[0]!.of_reviews} reviews of ${widest.on[0]!.id}`,
            next: widest.stopped
              ? `Not since ${shortDay(widest.last)}, so it seems solved.`
              : isFile(widest.topic)
                ? 'Tell agents what goes wrong in this file.'
                : widest.on.length > 1
                  ? 'Make it a rule for every ticket.'
                  : 'Make it a rule in the ticket.',
          },
          most && {
            key: 'cause',
            what: `${causeWords[most.cause as keyof typeof causeWords]}: ${percent(most.findings, problems)} of all problems`,
            next: `${most.findings} times${most.guessed ? `, ${most.guessed === most.findings ? 'all' : most.guessed} only suggested` : ''}. ${advice[most.cause as Cause]}`,
          },
        ]}
      />
      <div className="two">
        <section>
          <h2>Why work was sent back</h2>
          <Bars
            rows={causes
              .filter((c) => c.cause !== 'none')
              .map((c) => ({
                key: c.cause,
                label: causeWords[c.cause as keyof typeof causeWords],
                size: c.findings,
                text: `${c.findings}×`,
              }))}
          />
          {guessed > 0 && (
            <p className="quiet">
              {guessed} of {sum(reasons.map((r) => r.findings))} reasons are suggestions, not confirmed by
              you.
            </p>
          )}
          {!open && !reasons.length && (
            <p>{atOnce < tickets ? 'The reviews do not say it in a form that can be read.' : 'None.'}</p>
          )}
          {open > MANY ? (
            <p className="quiet">{open} more give no reason.</p>
          ) : (
            open > 0 && (
              <p>
                {!reasons.length && 'Not known yet. '}
                <a href="#/reasons">
                  {reasons.length
                    ? `Choose a reason for ${open} more`
                    : `Choose reasons for ${plural(open, 'problem')}`}
                </a>
              </p>
            )
          )}
        </section>
        <section>
          <h2>Reviews until done</h2>
          <Bars
            rows={rounds.map((r) => ({
              key: String(r.reviews),
              label: r.reviews === 6 ? '6 or more' : plural(r.reviews, 'review'),
              size: r.tickets,
              text: plural(r.tickets, 'ticket'),
            }))}
          />
        </section>
        <section>
          <h2>Problems that kept coming back</h2>
          {topics.length ? (
            <ul className="plainlist">
              {topics.slice(0, 8).map((t) => (
                <li key={t.topic}>
                  <b title={t.topic}>{shortTopic(t.topic)}</b>
                  <span className="quiet">
                    {t.on.length > 1 ? ' on ' : ' '}
                    {t.on.map((r, i) => (
                      <span key={r.id}>
                        {i > 0 && ', '}
                        <a href={'#/t/' + r.id}>{r.id}</a>
                        {t.on.length === 1 && `, ${r.reviews} of ${r.of_reviews} reviews`}
                      </span>
                    ))}
                    {t.stopped && `. Not since ${shortDay(t.last)}`}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>None.</p>
          )}
        </section>
        <section>
          <h2>Checks that failed most</h2>
          {checks.length ? (
            <Stacks
              rows={checks.slice(0, 8).map((c) => ({
                key: c.suite,
                label: c.suite,
                text: `${c.failures} of ${c.runs}${c.timeouts ? `, too slow ${c.timeouts}×` : ''}`,
                parts: [{ name: 'Failed', tone: 'plain-bar', size: c.failures, text: `${c.failures}×` }],
              }))}
            />
          ) : (
            <p>None.</p>
          )}
        </section>
        {weeks.length > 1 && (
          <section>
            <h2>Passed at once, by week</h2>
            <Bars
              rows={weeks.slice(-12).map((w) => ({
                key: w.week,
                label: shortDay(w.week),
                size: w.at_once / w.tickets,
                text: `${percent(w.at_once, w.tickets)} of ${w.tickets}`,
              }))}
            />
          </section>
        )}
        <section>
          <h2>Passed at once, by builder</h2>
          <Bars
            rows={builders.slice(0, 10).map((b) => ({
              key: b.builder,
              label: b.builder,
              size: b.at_once / b.tickets,
              text: `${percent(b.at_once, b.tickets)} of ${b.tickets}`,
            }))}
          />
        </section>
      </div>
    </>
  )
}
