import { useMemo, useState } from 'react'
import type { Floor, Lane } from '../types'
import { clock, compact, kindWords, span, troubleWords } from '../words'
import { Details } from './Details'
import { blocks, busy, doing, spent, together, wasDoing } from './time'

const FEW = 6 // helpers shown before the smaller ones share a row

/** What the rows need to know about the moment that is shown. */
export interface View {
  floor: Floor
  at: number
  live: boolean
  moving: boolean // now, or while replaying
  onPick: (text: string, x: number, y: number) => void
}

/** One agent that people talk to, and its helpers. */
export function Crew({ lanes, view }: { lanes: Lane[]; view: View }) {
  const [all, setAll] = useState(false),
    [open, setOpen] = useState<string | null>(null)
  const leads = lanes.filter((lane) => lane.lead),
    helpers = lanes.filter((lane) => !lane.lead),
    many = helpers.length > FEW + 2,
    shown = many && !all ? biggest(helpers) : helpers,
    rest = helpers.filter((lane) => !shown.includes(lane))
  return (
    <div className="crew">
      {[...leads, ...shown].map((lane) => (
        <Row
          key={lane.id}
          lane={lane}
          view={view}
          open={open === lane.id}
          onOpen={() => setOpen(open === lane.id ? null : lane.id)}
        />
      ))}
      {rest.length > 0 && <Rest lanes={rest} view={view} onOpen={() => setAll(true)} />}
      {many && all && (
        <button type="button" className="plain more" onClick={() => setAll(false)}>
          Show fewer
        </button>
      )}
    </div>
  )
}

/** Those at work first, then those that did most. They stay in the order in which they began. */
function biggest(helpers: Lane[]) {
  const first = [...helpers]
    .sort((a, b) => Number(!!b.now) - Number(!!a.now) || busy(b) - busy(a))
    .slice(0, FEW)
  return helpers.filter((lane) => first.includes(lane))
}

function Row({ lane, view, open, onOpen }: { lane: Lane; view: View; open: boolean; onOpen: () => void }) {
  const { at, live, moving } = view,
    now = live ? lane.now : wasDoing(lane, at),
    waits = now?.[0] === 'yours',
    begun = lane.lead || (lane.acts[0]?.[0] ?? 0) < at,
    tokens = begun ? spent(lane, at) : 0
  return (
    <div
      className={
        'lane' +
        (lane.lead ? ' lead' : '') +
        (now && !waits ? '' : ' off') +
        (now?.[0] === 'you' ? ' asks' : '')
      }
      data-row={lane.id}
    >
      <button
        type="button"
        className="lane-name"
        aria-expanded={open}
        aria-controls={'more-' + lane.id}
        onClick={onOpen}
      >
        <span title={lane.name}>
          {lane.name} {lane.ticket && !lane.name.includes(lane.ticket) && <em>{lane.ticket}</em>}
        </span>
        {(lane.lead || begun) && <Aim lane={lane} live={live} />}
      </button>
      <Track lane={lane} view={view} />
      <span className="lane-now">
        {now ? (
          <span>
            <i className={dot(now[0]) + (moving && !waits ? ' at-work' : '')} />
            {doing(now)}
          </span>
        ) : (
          begun && !lane.lead && <span>Done</span>
        )}
        {live && lane.trouble && <strong>{troubleWords(lane.trouble)}</strong>}
      </span>
      <span className="lane-tokens">{tokens ? compact(tokens) : ''}</span>
      {open && <Details lane={lane} at={at} live={live} />}
    </div>
  )
}

const dot = (kind: string) => 'dot k-' + ({ helpers: 'wait', yours: 'none' }[kind] ?? kind)

/** What it is for: the step it is at, or the title of its ticket or conversation. */
function Aim({ lane, live }: { lane: Lane; live: boolean }) {
  const text =
    (live && lane.lead && !lane.talk?.asked?.to && lane.talk?.asked?.text) ||
    (live && lane.step?.[0]) ||
    lane.goal ||
    (live && lane.note) ||
    lane.about ||
    (lane.last && `${lane.last[0] === 'write' ? 'Wrote' : 'Ran'} ${lane.last[1]}`)
  if (!text) return null
  return (
    <small title={text}>
      {lane.round && lane.round > 1 ? `Round ${lane.round}: ` : ''}
      {text}
    </small>
  )
}

/** The helpers that did least, in one row. */
function Rest({ lanes, view, onOpen }: { lanes: Lane[]; view: View; onOpen: () => void }) {
  const tokens = lanes.reduce((sum, lane) => sum + spent(lane, view.at), 0)
  return (
    <div className="lane off">
      <button type="button" className="lane-name" aria-expanded={false} onClick={onOpen}>
        <span>{lanes.length} smaller helpers</span>
      </button>
      <Track lane={together(lanes)} view={view} />
      <span className="lane-now" />
      <span className="lane-tokens">{tokens ? compact(tokens) : ''}</span>
    </div>
  )
}

function Track({ lane, view: { floor, at, onPick } }: { lane: Lane; view: View }) {
  const { start, end } = floor,
    percent = (seconds: number) => (100 * seconds) / (end - start),
    drawn = useMemo(() => blocks(lane.acts, start, end), [lane, start, end])
  return (
    <div className="lane-track" onMouseLeave={() => onPick('', 0, 0)}>
      {drawn
        .filter(([from]) => from < at)
        .map(([from, to, kind, name]) => (
          <i
            key={from}
            className={'k-' + kind}
            style={{
              left: percent(from - start) + '%',
              width: `max(2px, calc(${percent(Math.min(to, at) - from)}% - 1px))`,
            }}
            onMouseMove={(event) =>
              onPick(
                `${kindWords[kind]}${name ? ' ' + name : ''}, ${clock(from)}, ${span(to - from)}`,
                event.clientX,
                event.clientY,
              )
            }
          />
        ))}
    </div>
  )
}
