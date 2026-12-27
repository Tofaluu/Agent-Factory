import { useState } from 'react'
import { Alerts } from '../Attention'
import { AwayNote } from '../Away'
import { Biggest } from '../Conclusions'
import { Waiting } from '../parts'
import { Usage } from '../Side'
import type { Floor, Lane, Now } from '../types'
import { clock, plural, troubleWords } from '../words'
import { Hours, Replay } from './Controls'
import { Crew } from './Crew'
import { Sums } from './Sums'
import { ticks, working } from './time'
import { useFloor } from './useFloor'

export function LivePage({ data, again }: { data: Now; again: () => void }) {
  const shown = useFloor(),
    [tip, setTip] = useState({ text: '', x: 0, y: 0 }),
    { floor, at, live, until } = shown
  if (!floor) return <Waiting error={shown.error} />
  const { lanes } = floor,
    groups = [...new Set(lanes.map((lane) => lane.group))],
    view = {
      floor,
      at,
      live,
      moving: live || shown.playing,
      onPick: (text: string, x: number, y: number) => setTip({ text, x, y }),
    }
  return (
    <>
      <div className="top">
        <div>
          <Headline lanes={lanes} at={at} live={live} />
          {live && <Stuck lanes={lanes} />}
          {live && <Yours lanes={lanes} />}
          {data.searched && (
            <p className="quiet">
              No sessions of Claude Code or Codex{data.project && ` in ${data.project}`} yet. Looked in{' '}
              {data.searched.join(' and ')}
            </p>
          )}
        </div>
        {!until && <Usage limits={data.limits} />}
      </div>
      {!until && (
        <>
          {data.away && <AwayNote away={data.away} tickets={data.tickets} changed={again} />}
          <Alerts data={data} changed={again} />
          <Biggest />
        </>
      )}
      <Hours shown={shown} floor={floor} lanes={lanes} />
      {lanes.length > 0 && (
        <>
          <div className="floor">
            {groups.map((group) => (
              <Crew key={group} lanes={lanes.filter((lane) => lane.group === group)} view={view} />
            ))}
            <Scale floor={floor} at={at} live={live} />
          </div>
          <Replay shown={shown} floor={floor} />
          <Sums lanes={lanes} at={at} />
        </>
      )}
      {tip.text && (
        <div className="hint" style={{ left: Math.min(tip.x + 12, innerWidth - 260), top: tip.y + 16 }}>
          {tip.text}
        </div>
      )}
    </>
  )
}

function Headline({ lanes, at, live }: { lanes: Lane[]; at: number; live: boolean }) {
  const count = lanes.filter((lane) => working(lane, at, live)).length
  if (!lanes.length) return <h1>Nobody worked here</h1>
  if (count) return <h1>{plural(count, 'agent')} working</h1>
  return <h1>{live ? 'Nobody is working' : 'Nobody was working'}</h1>
}

/** Agents that a person may have to help. */
function Stuck({ lanes }: { lanes: Lane[] }) {
  return lanes
    .filter((lane) => lane.trouble)
    .map(({ id, name, trouble }) => (
      <p key={id} className="stuck">
        {name}
        {trouble!.kind === 'slow' ? ': ' : ' may be stuck: '}
        {troubleWords(trouble!, true)}
      </p>
    ))
}

/** Conversations whose turn is over. An older one does not count while a newer one of the same tool goes on. */
function Yours({ lanes }: { lanes: Lane[] }) {
  const leads = lanes.filter((lane) => lane.lead),
    waits = leads.filter((lane) => lane.now?.[0] === 'yours' || lane.now?.[0] === 'you'),
    newest = waits.filter(
      (lane) =>
        !leads.some(
          (other) =>
            other !== lane &&
            other.tool === lane.tool &&
            other.about === lane.about &&
            (other.now?.[0] !== 'yours' || (other.since ?? 0) > (lane.since ?? 0)),
        ),
    ),
    names = newest.map(({ name, about }) => name.replace(/ \d+$/, '') + (about ? ' in ' + about : ''))
  if (!names.length) return null
  return (
    <p className="yours">
      {names.length > 3 ? `${names.length} conversations` : names.join(' and ')}{' '}
      {names.length > 1 ? 'wait' : 'waits'} for you
    </p>
  )
}

/** The times below the rows, and the line at the moment shown. */
function Scale({ floor: { start, end }, at, live }: { floor: Floor; at: number; live: boolean }) {
  const percent = (moment: number) => (100 * (moment - start)) / (end - start || 1),
    place = percent(at)
  return (
    <>
      <div className="ticks" aria-hidden="true">
        <div>
          {ticks(start, end)
            .filter((moment) => Math.abs(percent(moment) - place) > 7)
            .map((moment) => (
              <span key={moment} style={{ left: percent(moment) + '%' }}>
                {clock(moment)}
              </span>
            ))}
        </div>
        <em>New tokens</em>
      </div>
      <div className="needle" aria-hidden="true">
        <i style={{ left: place + '%' }}>
          <b style={{ transform: `translateX(-${place}%)` }}>{live ? 'Now' : clock(at)}</b>
        </i>
      </div>
    </>
  )
}
