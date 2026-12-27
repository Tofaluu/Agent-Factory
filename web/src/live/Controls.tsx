import type { Floor, Lane } from '../types'
import { clock, kindWords } from '../words'
import { kinds, share } from './time'
import type { Shown } from './useFloor'

const ranges = [1, 2, 4, 12, 24]
const day = (seconds: number) =>
  new Date(seconds * 1000).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })

/** Which hours to show, and what the colours mean. */
export function Hours({ shown, floor, lanes }: { shown: Shown; floor: Floor; lanes: Lane[] }) {
  const { hours, until, choose } = shown,
    later = floor.end + hours * 3600,
    reachesNow = later > Date.now() / 1000 - hours * 900,
    asked = share(lanes, shown.at).some(([kind]) => kind === 'you')
  return (
    <div className="bar">
      <div className="pick" role="group" aria-label="How much time to show">
        {ranges.map((length) => (
          <button
            key={length}
            type="button"
            aria-pressed={hours === length}
            onClick={() => choose(length, until)}
          >
            {length} h
          </button>
        ))}
      </div>
      <div className="pick" role="group" aria-label="When">
        <button type="button" onClick={() => choose(hours, floor.start)} aria-label="Earlier">
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="m12 5-5 5 5 5" />
          </svg>
        </button>
        <span>{until ? `${day(floor.start)}, ${clock(floor.start)} to ${clock(floor.end)}` : 'Now'}</span>
        <button
          type="button"
          disabled={!until}
          onClick={() => choose(hours, reachesNow ? null : later)}
          aria-label="Later"
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="m8 5 5 5-5 5" />
          </svg>
        </button>
      </div>
      <ul className="key">
        {kinds
          .filter((kind) => kind !== 'you' || asked)
          .map((kind) => (
            <li key={kind}>
              <i className={'dot k-' + kind} />
              {kindWords[kind]}
              {kind === 'wait' && ' for helpers'}
            </li>
          ))}
      </ul>
    </div>
  )
}

export function Replay({ shown, floor }: { shown: Shown; floor: Floor }) {
  const { at, playing, play, go } = shown,
    whole = floor.end - floor.start || 1
  return (
    <div className="replay">
      <button type="button" className="go" onClick={play}>
        {playing ? 'Pause' : 'Replay'}
      </button>
      <input
        type="range"
        min={0}
        max={1000}
        value={Math.round((1000 * (at - floor.start)) / whole)}
        aria-label="Moment"
        aria-valuetext={clock(at)}
        onChange={({ target }) =>
          go(+target.value >= 1000 ? null : floor.start + (+target.value / 1000) * whole)
        }
      />
      <span>
        {shown.back && (
          <button type="button" className="plain" onClick={() => go(null)}>
            {shown.until ? 'To the end' : 'Back to now'}
          </button>
        )}
      </span>
    </div>
  )
}
