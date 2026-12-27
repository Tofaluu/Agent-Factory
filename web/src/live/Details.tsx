import type { Lane } from '../types'
import { clock, kindWords, plural, sessionPage, span } from '../words'
import { repeats, share } from './time'

/** What opens below a row: its aim, its time, its last steps and what it ran more than once. */
export function Details({ lane, at, live }: { lane: Lane; at: number; live: boolean }) {
  const time = share([lane], at),
    runs = repeats([lane], at).slice(0, 5),
    last = lane.acts
      .filter(([start, , , name]) => start < at && name)
      .slice(-6)
      .reverse()
  return (
    <div className="lane-more" id={'more-' + lane.id}>
      {lane.goal && <p className="wide goal">{lane.goal}</p>}
      {live && lane.note && <p className="wide">In its own words: {lane.note}</p>}
      {live && lane.step && (
        <p className="wide">
          Step {lane.step[1] + 1} of {lane.step[2]}: {lane.step[0]}
        </p>
      )}
      <div>
        <h3>Time</h3>
        {time.map(([kind, seconds]) => (
          <p key={kind}>
            <i className={'dot k-' + kind} />
            {kindWords[kind]}
            <b>{span(seconds)}</b>
          </p>
        ))}
        {!time.length && <p className="quiet">Did nothing itself</p>}
      </div>
      <div>
        <h3>Last steps</h3>
        {last.map(([start, , kind, name]) => (
          <p key={start}>
            <span className="quiet">{clock(start)}</span> {kindWords[kind]} {name}
          </p>
        ))}
        {!last.length && <p className="quiet">No named files or scripts</p>}
      </div>
      <div>
        <h3>Run again</h3>
        {runs.map((run) => (
          <p key={run.name}>
            {run.name}
            <b>
              {run.times}×{run.failed > 0 && `, ${run.failed} failed`}
            </b>
          </p>
        ))}
        {!runs.length && <p className="quiet">Nothing twice</p>}
      </div>
      <p className="wide">
        {lane.jobs > 1 && `${plural(lane.jobs, 'agent')} one after another. `}
        {lane.ticket ? <a href={'#/t/' + lane.ticket}>Open {lane.ticket}</a> : lane.about}{' '}
        <a href={sessionPage(lane.id)}>Open this {lane.lead ? 'conversation' : 'helper'}</a>
      </p>
    </div>
  )
}
