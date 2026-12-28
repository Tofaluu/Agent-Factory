import { useState } from 'react'
import { put } from './data'
import { messageFor } from './messages'
import type { Alert, Now } from './types'
import { ago, compact, plural, shortDay, toolWords, upper, when } from './words'

const Ticket = ({ id }: { id: string }) => <a href={'#/t/' + id}>{id}</a>

function words(a: Alert) {
  const id = a.about ?? ''
  switch (a.kind) {
    case 'owner':
      return {
        what: (
          <>
            <Ticket id={id} /> is waiting for you
          </>
        ),
        why: (
          <>
            {a.title}. <b>{a.detail ? upper(a.detail) : 'It does not say what for.'}</b>
          </>
        ),
      }
    case 'loop':
      return {
        what: (
          <>
            <Ticket id={id} /> was sent back {plural(a.level, 'time')}
          </>
        ),
        why: `${a.detail ? `“${a.detail}” came back in ${a.amount} of those reviews. ` : ''}Change the approach or the ticket before another round.`,
      }
    case 'limit': {
      const tool = toolWords[a.title as 'codex' | 'claude']
      return a.detail === 'early'
        ? {
            what: <>{tool} may run out before its limit resets</>,
            why: `${a.amount}% is used. At the pace of the last day it is gone ${when(a.at)}.`,
          }
        : {
            what: (
              <>
                {tool}{' '}
                {a.detail === 'out' ? 'has no usage left' : `has ${100 - (a.amount ?? 0)}% of its usage left`}
              </>
            ),
            why: `It resets ${when(a.at)}.`,
          }
    }
    case 'unmerged':
      return {
        what: (
          <>
            <Ticket id={id} /> is approved but not merged
          </>
        ),
        why: `Approved ${ago(a.at)}. ${a.title}`,
      }
    case 'slow':
      return {
        what: (
          <>
            A {a.detail} of <Ticket id={id} /> is taking long
          </>
        ),
        why: `It started ${ago(a.at)}. Usually it takes ${plural(a.amount ?? 0, 'minute')}. It may have stopped.`,
      }
    case 'check':
      return {
        what: (
          <>
            {id} failed {plural(a.level, 'time')} this week
          </>
        ),
        why: `In ${plural(a.amount ?? 0, 'ticket')}, last ${ago(a.at)}.${a.detail === 'timeout' ? ' Each time it ran out of time, which often means a busy computer.' : ''}`,
      }
    case 'conversation':
      return {
        what: (
          <>
            One {toolWords[a.title as 'codex' | 'claude']} conversation re-read {compact(a.amount ?? 0)}{' '}
            tokens this week
          </>
        ),
        why: `It started on ${shortDay(a.detail ?? '')} and is over a quarter of all input. All of it is read again at every step, so a fresh conversation costs less.`,
      }
    case 'quiet':
      return {
        what: <>{plural(a.level, 'unfinished ticket')} went quiet</>,
        why: (
          <>
            Finish or set aside:{' '}
            {(a.title ?? '').split(', ').map((t, i) => (
              <span key={t}>
                {i > 0 && ', '}
                <Ticket id={t} />
              </span>
            ))}
          </>
        ),
      }
  }
}

/** Copies a text ready to paste to an agent. The words change for a moment, so that the reader sees it worked. */
export function Copy({ to, text }: { to: string; text: string }) {
  const [said, setSaid] = useState('')
  const copy = () =>
    navigator.clipboard
      .writeText(text)
      .then(
        () => setSaid('Copied, paste it to ' + to),
        () => setSaid('The browser did not allow copying'),
      )
      .then(() => setTimeout(() => setSaid(''), 4000))
  return (
    <button type="button" onClick={copy} title={text}>
      <span aria-live="polite">{said || `Copy a message for ${to}`}</span>
    </button>
  )
}

/** What needs a person, folded into one line. */
export function Alerts({
  data: { attention: alerts, tickets, hidden },
  changed,
}: {
  data: Now
  changed: () => void
}) {
  const [error, setError] = useState(''),
    run = (doing: Promise<unknown>) =>
      doing.then(
        () => {
          setError('')
          changed()
        },
        (e: Error) => setError(e.message),
      )
  if (!alerts.length && !hidden) return null
  const first = alerts[0] && words(alerts[0]).what
  return (
    <details
      className={'alerts' + (alerts.some((a) => a.kind === 'owner' || a.detail === 'out') ? ' is-you' : '')}
    >
      <summary>
        {first ? (
          <span>
            {first}
            {alerts.length > 1 && (
              <span className="quiet"> and {plural(alerts.length - 1, 'more thing')} to look at</span>
            )}
          </span>
        ) : (
          <span className="quiet">Nothing needs you</span>
        )}
      </summary>
      <ul>
        {alerts.map((a) => {
          const { what, why } = words(a),
            message = messageFor(a, tickets)
          return (
            <li key={a.key}>
              <div>
                <h3>{what}</h3>
                <p>{why}</p>
              </div>
              <div className="acts">
                {message && <Copy {...message} />}
                <button
                  type="button"
                  className="plain"
                  onClick={() => run(put('/api/hidden', { key: a.key, level: a.level }))}
                >
                  Hide<span className="unseen"> “{a.about ?? a.kind}”</span>
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      {hidden > 0 && (
        <p className="quiet">
          {plural(hidden, 'alert')} hidden until worse.{' '}
          <button
            type="button"
            className="plain"
            onClick={() => run(put('/api/hidden', undefined, 'DELETE'))}
          >
            Show
          </button>
        </p>
      )}
      {error && (
        <p className="warn" role="alert">
          {error}
        </p>
      )}
    </details>
  )
}
