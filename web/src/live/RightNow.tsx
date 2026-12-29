import { useState } from 'react'
import type { Lane, Step } from '../types'
import { clock, firstSentence, plural, span, troubleWords } from '../words'
import { working } from './time'

const MOST = 8,
  OF_HELPER = 2 // steps; the agent that you talk to shows all

/** One short row for each agent at work: what it is for and what it is doing. A click shows its words and steps. */
export function RightNow({ lanes, at }: { lanes: Lane[]; at: number }) {
  const [open, setOpen] = useState<string | null>(null),
    rank = (lane: Lane) => (lane.now?.[0] === 'you' ? 2 : lane.trouble ? 1 : 0),
    busy = lanes
      .filter((lane) => working(lane, 0, true) || ['helpers', 'you'].includes(lane.now?.[0] ?? ''))
      .sort((a, b) => rank(b) - rank(a)),
    rest = busy.length - MOST
  if (!busy.length) return null
  return (
    <ul className="right-now">
      {busy.slice(0, MOST).map((lane) => (
        <Agent
          key={lane.id}
          lane={lane}
          at={at}
          open={open === lane.id}
          onOpen={() => setOpen(open === lane.id ? null : lane.id)}
        />
      ))}
      {rest > 0 && <li className="quiet">and {plural(rest, 'more agent')}, below</li>}
    </ul>
  )
}

function Agent({ lane, at, open, onOpen }: { lane: Lane; at: number; open: boolean; onOpen: () => void }) {
  const { talk, trouble, now } = lane,
    you = now?.[0] === 'you',
    waits = now?.[0] === 'helpers',
    asked = lane.lead ? talk?.asked : null,
    task = lane.lead ? null : (lane.task ?? talk?.asked?.text),
    said = talk?.said?.text ?? (waits ? null : (lane.note ?? lane.step?.[0])),
    steps = (talk?.steps ?? []).slice(lane.lead ? 0 : -OF_HELPER).reverse(),
    long = at - (lane.turn ?? at),
    // A helper is known by its task. The agent that you talk to is known by what it says.
    lines = (
      lane.lead
        ? [said && firstSentence(said), asked && `You ${asked.to ? 'answered' : 'asked'} “${asked.text}”`]
        : [task && firstSentence(task), said && firstSentence(said)]
    ).filter((line, i, all) => line && line !== lane.name && all.indexOf(line) === i),
    shown = lines.length ? lines : steps[0] ? [told(steps[0])] : []
  return (
    <li className={you ? 'asks' : undefined}>
      <h2>
        <button type="button" aria-expanded={open} aria-controls={'now-' + lane.id} onClick={onOpen}>
          {lane.name}
        </button>
        <small>
          {you
            ? 'Waiting for you'
            : waits
              ? 'Waiting for helpers'
              : long >= 60
                ? `Working for ${span(long)}`
                : 'Just started'}
        </small>
      </h2>
      <div className="gist">
        {trouble && (
          <strong>
            {trouble.kind === 'slow' ? '' : 'May be stuck: '}
            {troubleWords(trouble, true)}
          </strong>
        )}
        {shown.map((line) => (
          <p key={line}>{line}</p>
        ))}
      </div>
      {open && (
        <div className="words" id={'now-' + lane.id}>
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
            {said && said !== task && (
              <>
                <dt>{waits ? 'Last said' : 'Now'}</dt>
                <dd>{said}</dd>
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
        </div>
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
