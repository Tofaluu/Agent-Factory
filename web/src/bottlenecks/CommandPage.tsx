import { useData } from '../data'
import { Stacks, Waiting } from '../parts'
import type { CommandDetail, Failure, Share } from '../types'
import { commandName, plural, span, toolWords } from '../words'
import { chosenDays } from './days'

/** What is behind the time of one script: for which tickets, by which agents, and how much of it was needed. */
export function CommandPage({ name }: { name: string }) {
  const days = chosenDays(),
    { data, error } = useData<CommandDetail>(`/api/command?name=${encodeURIComponent(name)}&days=${days}`)
  if (!data) return <Waiting error={error} />
  const { times, known, failed, failed_seconds, again, again_seconds } = data
  return (
    <>
      <p className="quiet">
        <a href="#/time">Bottlenecks</a>,{' '}
        {days > 365 ? 'all time' : days === 1 ? 'today' : `last ${days} days`}
      </p>
      <h1>
        {commandName(data)} kept agents waiting for {span(data.seconds)}
      </h1>
      <p className="big">
        {plural(times, 'run')}, usually {span(data.usual)} long, at most {span(data.longest)}.
      </p>
      <ul className="plainlist">
        {failed > 0 && (
          <li>
            <b>{failed} failed</b>, of {known} with a known result. That took {span(failed_seconds)}.
            <Failures of={data.errors} />
          </li>
        )}
        {again_seconds >= 60 && (
          <li>
            <b>{plural(again, 'run')} without an edit</b> since the same agent&#39;s last one. That took{' '}
            {span(again_seconds)}.
          </li>
        )}
        {data.alongside >= 60 && (
          <li>
            <b>{span(data.alongside)} more in the background</b>, while the agent did something else or waited
            for another command.
          </li>
        )}
        {data.chain && (
          <li>
            These commands ran several scripts at once
            {data.alone ? `. Alone, ${data.script} usually takes ${span(data.alone)}` : ''}.
          </li>
        )}
      </ul>
      <div className="two">
        <Shares title="What agents ran it for" of={data.purposes} />
        <Shares title="What ran together" of={data.together} />
        <Shares title="Tickets and projects" of={data.tickets} />
        <Shares title="By whom" of={data.agents} />
      </div>
    </>
  )
}

function Failures({ of }: { of: Failure[] }) {
  if (!of.some((e) => e.name)) return <> The logs do not say why.</>
  return (
    <ul className="plainlist">
      {of.map((e) => (
        <li key={e.name ?? ''} className="quiet">
          {e.times}× {e.example ?? 'not told'}
        </li>
      ))}
    </ul>
  )
}

function Shares({ title, of }: { title: string; of: Share[] }) {
  if (!of.length) return null
  return (
    <section>
      <h2>{title}</h2>
      <Stacks
        rows={of.map((s, i) => ({
          key: (s.name ?? s.rest) + String(i),
          label: !s.name ? (
            <span className="quiet">{s.rest === 'small' ? 'All others' : 'Not known'}</span>
          ) : s.ticket ? (
            <>
              <a href={'#/t/' + s.ticket}>{s.ticket}</a> {s.title}
            </>
          ) : s.name === s.tool ? (
            toolWords[s.tool]
          ) : (
            s.name.replaceAll('_', ' ')
          ),
          text: `${span(s.seconds)}, ${s.times}×${s.failed ? `, ${s.failed} failed` : ''}`,
          parts: [{ name: 'Running', tone: 'k-run', size: s.seconds, text: span(s.seconds) }],
        }))}
      />
    </section>
  )
}
