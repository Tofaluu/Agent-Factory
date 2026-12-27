import type { Lane, Step } from '../types'
import { clock, plural, span, troubleWords } from '../words'
import { working } from './time'

const MOST = 8,
  OF_HELPER = 2 // steps; the agent that you talk to shows all

/** For each agent at work: what it was asked, what it says it is doing, and its latest steps. */
export function RightNow({ lanes, at }: { lanes: Lane[]; at: number }) {
  const busy = lanes
      .filter((lane) => working(lane, 0, true) || lane.now?.[0] === 'helpers')
      .sort((a, b) => Number(!!b.trouble) - Number(!!a.trouble)),
    rest = busy.length - MOST
  if (!busy.length) return null
  return (
    <ul className="right-now">
      {busy.slice(0, MOST).map((lane) => (
        <Agent key={lane.id} lane={lane} at={at} />
      ))}
      {rest > 0 && <li className="quiet">and {plural(rest, 'more agent')}, below</li>}
    </ul>
  )
}

function Agent({ lane, at }: { lane: Lane; at: number }) {
  const { talk, trouble, now } = lane,
    waits = now?.[0] === 'helpers',
    asked = lane.lead ? talk?.asked : null,
    task = lane.lead ? null : (lane.task ?? talk?.asked?.text),
    said = talk?.said?.text ?? (waits ? null : (lane.note ?? lane.step?.[0])),
    steps = (talk?.steps ?? []).slice(lane.lead ? 0 : -OF_HELPER).reverse(),
    long = at - (lane.turn ?? at)
  return (
    <li>
      <h2>
        {lane.name}{' '}
        <small>
          {waits ? 'Waiting for helpers' : long >= 60 ? `Working for ${span(long)}` : 'Just started'}
        </small>
      </h2>
      {trouble && (
        <strong>
          {trouble.kind === 'slow' ? '' : 'May be stuck: '}
          {troubleWords(trouble, true)}
        </strong>
      )}
      <dl>
        {asked && (
          <>
            <dt>You asked</dt>
            <dd>
              “{asked.text}”{asked.to && <small>answering “{asked.to}”</small>}
            </dd>
          </>
        )}
        {task && task !== lane.name && (
          <>
            <dt>Its task</dt>
            <dd>{task}</dd>
          </>
        )}
        {said && (
          <>
            <dt>{waits ? 'Last said' : 'Now'}</dt>
            <dd className="said">{said}</dd>
          </>
        )}
      </dl>
      {steps.length > 0 && (
        <ol>
          {steps.map((step) => (
            <li key={step.at + step.kind + step.text}>
              <time>{clock(step.at)}</time>
              <span>
                {told(step)}
                {step.failed && <b>failed</b>}
                {step.open && step.kind !== 'run' && !waits && <em>now</em>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </li>
  )
}

function told({ kind, text, times, open }: Step) {
  const more = times > 1 ? ` and ${times - 1} more` : ''
  switch (kind) {
    case 'read':
      return text ? `Read ${text}${more}` : 'Searched the files'
    case 'write':
      return text ? `Changed ${text}${times > 1 ? `, ${times} edits` : ''}` : 'Changed files'
    case 'run':
      return `${open ? 'Running' : 'Ran'} ${text}`
    case 'code':
      return times > 1 ? `Ran ${times} short scripts` : 'Ran a short script'
    case 'helper':
      return text ? `Started a helper: ${text}` : 'Started a helper'
    case 'web':
      return 'Looked something up on the web'
    default:
      return text
  }
}
