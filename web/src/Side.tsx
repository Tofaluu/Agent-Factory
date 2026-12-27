import { useState } from 'react'
import { put } from './data'
import type { Limit } from './types'
import { shortDay, toolWords } from './words'

const windowWords = (minutes: number) =>
  minutes === 10080
    ? 'this week'
    : minutes % 1440
      ? `these ${Math.round(minutes / 60)} hours`
      : `these ${minutes / 1440} days`
const moment = (iso: string) => {
  const d = new Date(iso)
  return d.toLocaleString(
    undefined,
    Math.abs(d.getTime() - Date.now()) < 20 * 36e5
      ? { hour: 'numeric', minute: '2-digit' }
      : { weekday: 'long', hour: 'numeric' },
  )
}

/** How much of each usage limit is left. Claude writes its limit down only when it is reached, so it shows up only then. */
export function Usage({ limits }: { limits: Limit[] }) {
  const known = limits.filter((l) => Date.parse(l.resets_at) > Date.now())
  return (
    known.length > 0 && (
      <ul className="usage">
        {known.map((l) => {
          const left = Math.max(0, Math.round(100 - l.used)),
            early = l.runs_out && Date.parse(l.runs_out) < Date.parse(l.resets_at)
          return (
            <li key={l.tool + l.minutes} title={`Resets ${moment(l.resets_at)} on ${shortDay(l.resets_at)}`}>
              <span>
                <b>{toolWords[l.tool]}</b>{' '}
                {left ? `${left}% left ${windowWords(l.minutes)}` : `is out until ${moment(l.resets_at)}`}
              </span>
              <progress
                max={100}
                value={left}
                aria-label={`${toolWords[l.tool]}: usage left`}
                className={left <= 20 ? 'low' : undefined}
              />
              {early && left > 0 && <small>Runs out {moment(l.runs_out!)} at this pace</small>}
            </li>
          )
        })}
      </ul>
    )
  )
}

export function Notify({ on, changed }: { on: boolean; changed: () => void }) {
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false)
  const turn = () => {
    setBusy(true)
    put('/api/notify', { on: !on })
      .then(
        () => {
          setError('')
          changed()
        },
        () => setError('Windows did not show a notification. Check Settings, System, Notifications.'),
      )
      .finally(() => setBusy(false))
  }
  return (
    <>
      <button type="button" className="plain" disabled={busy} onClick={turn}>
        {on ? 'Turn notifications off' : 'Notify me when it is my turn'}
      </button>
      {error && <span role="alert">{error}</span>}
    </>
  )
}
