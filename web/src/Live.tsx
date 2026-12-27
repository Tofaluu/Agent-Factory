import { useEffect, useMemo, useRef, useState } from 'react'
import { Alerts } from './Attention'
import { AwayNote } from './Away'
import { useData } from './data'
import { Usage } from './Side'
import type { Floor, Kind, Lane, Now } from './types'
import { clock, compact, kindWords, plural, span } from './words'

const kinds: Kind[] = ['think', 'write', 'run', 'wait', 'you'],
  ranges = [1, 2, 4, 12, 24],
  FEW = 6,
  SPEED = 60 // replay: a minute each second for an hour, faster for more
const doing = (now: [string, string] | null) =>
  !now
    ? ''
    : now[0] === 'helpers'
      ? 'Waiting for helpers'
      : now[0] === 'yours' || now[0] === 'you'
        ? 'Waiting for you'
        : kindWords[now[0] as Kind] + (now[1] ? ' ' + now[1] : '')
const working = (l: Lane, at: number, live: boolean) =>
  live
    ? l.now && l.now[0] !== 'yours' && l.now[0] !== 'helpers' && l.now[0] !== 'you'
    : l.acts.some((a) => a[0] <= at && a[1] > at && a[2] !== 'you')

/** What a lane was doing at a moment of the past. */
function then(l: Lane, at: number): [string, string] | null {
  const a = l.acts.find((x) => x[0] <= at && x[1] > at)
  return a ? [a[2], a[3]] : null
}

const CELLS = 360 // about two pixels each

/** Cuts the time into small cells and gives each the kind that filled most of it, so that a mixed stretch looks mixed at every scale. */
function blocks(acts: Lane['acts'], start: number, end: number) {
  const size = (end - start) / CELLS,
    cells = new Map<number, Map<Kind, [number, string, number]>>() // seconds, name, its seconds
  for (const [s, e, k, n] of acts)
    for (let c = Math.floor(Math.max(s, start) / size); c * size < Math.min(e, end); c++) {
      const long = Math.min(e, (c + 1) * size) - Math.max(s, c * size),
        cell = cells.get(c) ?? new Map(),
        old = cell.get(k)
      cell.set(k, [
        (old?.[0] ?? 0) + long,
        !old || (n && long > old[2]) ? n : old[1],
        Math.max(old?.[2] ?? 0, long),
      ])
      cells.set(c, cell)
    }
  const out: [number, number, Kind, string][] = []
  for (const [c, cell] of [...cells].sort((x, y) => x[0] - y[0])) {
    const [k, [, n]] = [...cell].sort((x, y) => y[1][0] - x[1][0])[0]!,
      from = Math.max(c * size, start),
      to = Math.min((c + 1) * size, end),
      last = out[out.length - 1]
    if (last && from - last[1] < size / 2 && last[2] === k && (last[3] === n || !n || !last[3])) {
      last[1] = to
      last[3] ||= n
    } else out.push([from, to, k, n])
  }
  return out
}

function Track({
  lane,
  start,
  end,
  at,
  onPick,
}: {
  lane: Lane
  start: number
  end: number
  at: number
  onPick: (text: string, x: number, y: number) => void
}) {
  const whole = end - start,
    drawn = useMemo(() => blocks(lane.acts, start, end), [lane, start, end])
  return (
    <div className="lane-track" onMouseLeave={() => onPick('', 0, 0)}>
      {drawn.map(
        ([s, e, k, n]) =>
          s < at && (
            <i
              key={s}
              className={'k-' + k}
              style={{
                left: (100 * (s - start)) / whole + '%',
                width: `max(2px, calc(${(100 * (Math.min(e, at) - s)) / whole}% - 1px))`,
              }}
              onMouseMove={(ev) =>
                onPick(
                  `${kindWords[k]}${n ? ' ' + n : ''}, ${clock(s)}, ${span(e - s)}`,
                  ev.clientX,
                  ev.clientY,
                )
              }
            />
          ),
      )}
    </div>
  )
}

function Details({ lane, at }: { lane: Lane; at: number }) {
  const time = share([lane], at),
    runs = again([lane], at),
    last = lane.acts
      .filter((a) => a[0] < at && a[3])
      .slice(-6)
      .reverse()
  return (
    <div className="lane-more" id={'more-' + lane.id}>
      <div>
        <h3>Time</h3>
        {time.map(([k, n]) => (
          <p key={k}>
            <i className={'dot k-' + k} />
            {kindWords[k]}
            <b>{span(n)}</b>
          </p>
        ))}
        {!time.length && <p className="quiet">Did nothing itself</p>}
      </div>
      <div>
        <h3>Last steps</h3>
        {last.map((a) => (
          <p key={a[0]}>
            <span className="quiet">{clock(a[0])}</span> {kindWords[a[2]]} {a[3]}
          </p>
        ))}
        {!last.length && <p className="quiet">No named files or scripts</p>}
      </div>
      <div>
        <h3>Ran most</h3>
        {runs.slice(0, 5).map((r) => (
          <p key={r.name}>
            {r.name}
            <b>{r.times}×</b>
          </p>
        ))}
        {!runs.length && <p className="quiet">Nothing twice</p>}
      </div>
      {(lane.ticket || lane.about || lane.jobs > 1) && (
        <p className="wide">
          {lane.jobs > 1 && `${plural(lane.jobs, 'agent')} one after another. `}
          {lane.ticket && <a href={'#/t/' + lane.ticket}>Open {lane.ticket}</a>}
          {!lane.ticket && lane.about}
        </p>
      )}
    </div>
  )
}

const share = (lanes: Lane[], at: number) =>
  kinds
    .map(
      (k) =>
        [
          k,
          lanes.reduce(
            (n, l) =>
              n + l.acts.reduce((m, a) => m + (a[2] === k ? Math.max(0, Math.min(a[1], at) - a[0]) : 0), 0),
            0,
          ),
        ] as const,
    )
    .filter((x) => x[1] > 0)
    .sort((a, b) => b[1] - a[1])
/** What ran more than once, without what takes no time worth a thought. */
function again(lanes: Lane[], at: number, worth = 0) {
  const seen = new Map<string, { name: string; times: number; seconds: number }>()
  for (const l of lanes)
    for (const [t, s, names] of l.runs)
      if (t < at)
        for (const name of names) {
          const r = seen.get(name) ?? { name, times: 0, seconds: 0 }
          r.times++
          r.seconds += Math.min(s, at - t)
          seen.set(name, r)
        }
  return [...seen.values()]
    .filter((r) => r.times > 1 && r.seconds >= worth)
    .sort((a, b) => b.times - a.times || b.seconds - a.seconds)
}
/** Round moments to mark, at most seven. */
function ticks(start: number, end: number) {
  const step = [600, 1200, 1800, 3600, 7200, 14400].find((s) => (end - start) / s <= 7) ?? 14400,
    shift = new Date(start * 1000).getTimezoneOffset() * 60,
    out: number[] = []
  for (let t = Math.ceil((start - shift) / step) * step + shift; t < end; t += step)
    if (t - start > (end - start) / 40 && end - t > (end - start) / 12) out.push(t)
  return out
}
const spent = (l: Lane, at: number) => l.spent.reduce((n, [t, m]) => n + (t < at ? m : 0), 0)

function Chart({
  title,
  rows,
  empty,
}: {
  title: string
  rows: { key: string; name: string; size: number; text: string; tone?: string }[]
  empty: string
}) {
  const most = Math.max(1, ...rows.map((r) => r.size))
  return (
    <section>
      <h2>{title}</h2>
      {rows.length ? (
        <ul className="sums">
          {rows.map((r) => (
            <li key={r.key}>
              <span>{r.name}</span>
              <b>{r.text}</b>
              <div aria-hidden="true">
                <i className={r.tone} style={{ width: (100 * r.size) / most + '%' }} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="quiet">{empty}</p>
      )}
    </section>
  )
}

export function LivePage({ data, again: reload }: { data: Now; again: () => void }) {
  const [hours, setHours] = useState(2),
    [until, setUntil] = useState<number | null>(null) // no end: until now
  const { data: floor, error } = useData<Floor>(
    `/api/live?hours=${hours}${until ? '&end=' + until : ''}`,
    until ? 60000 : 2000,
  )
  const [at, setAt] = useState<number | null>(null),
    [playing, setPlaying] = useState(false),
    [open, setOpen] = useState<string | null>(null),
    [all, setAll] = useState<string[]>([])
  const [tip, setTip] = useState({ text: '', x: 0, y: 0 }),
    held = useRef<Floor | null>(null)
  if (at === null && floor) held.current = floor // while looking back, the picture stands still
  const f = held.current ?? floor,
    live = at === null && !until,
    moment = at ?? f?.end ?? 0
  useEffect(() => {
    if (!playing || !f) return
    let frame = 0,
      before = performance.now(),
      t = at ?? f.start
    const step = (now: number) => {
      t += ((now - before) / 1000) * SPEED * Math.max(2, hours) * 2
      before = now
      if (t >= f.end) {
        setPlaying(false)
        setAt(null)
      } else {
        setAt(t)
        frame = requestAnimationFrame(step)
      }
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [playing])
  const choose = (h: number, end: number | null) => {
    setPlaying(false)
    setAt(null)
    setHours(h)
    setUntil(end)
  }
  if (!f)
    return error ? (
      <p className="warn" role="alert">
        {error}
      </p>
    ) : (
      <p className="quiet">Loading…</p>
    )

  const lanes = f.lanes,
    groups = [...new Set(lanes.map((l) => l.group))],
    count = lanes.filter((l) => working(l, moment, live)).length
  const waits = live ? lanes.filter((l) => l.lead && (l.now?.[0] === 'yours' || l.now?.[0] === 'you')) : []
  const newest = waits
    .filter(
      (l) =>
        !lanes.some(
          (o) =>
            o.lead &&
            o.tool === l.tool &&
            o.about === l.about &&
            o !== l &&
            (o.now?.[0] !== 'yours' || (o.since ?? 0) > (l.since ?? 0)),
        ),
    )
    .map((l) => l.name.replace(/ \d+$/, '') + (l.about ? ' in ' + l.about : ''))
  const time = share(lanes, moment),
    tokens = lanes
      .map((l) => ({ l, n: spent(l, moment) }))
      .filter((x) => x.n > 0)
      .sort((a, b) => b.n - a.n),
    runs = again(lanes, moment, 60)
  const place = (100 * (moment - f.start)) / (f.end - f.start || 1)
  return (
    <>
      <div className="top">
        <div>
          <h1>
            {!lanes.length
              ? 'Nobody worked here'
              : count
                ? `${plural(count, 'agent')} working`
                : live
                  ? 'Nobody is working'
                  : 'Nobody was working'}
          </h1>
          {newest.length > 0 && (
            <p className="yours">
              {newest.length > 3 ? `${newest.length} conversations` : newest.join(' and ')}{' '}
              {newest.length > 1 ? 'wait' : 'waits'} for you
            </p>
          )}
          {data.searched && (
            <p className="quiet">
              No sessions of Claude Code or Codex{data.project && ` in ${data.project}`} yet. Looked in{' '}
              {data.searched.join(' and ')}
            </p>
          )}
        </div>
        {!until && <Usage limits={data.limits} />}
      </div>
      {!until && data.away && <AwayNote away={data.away} tickets={data.tickets} changed={reload} />}
      {!until && <Alerts data={data} changed={reload} />}

      <div className="bar">
        <div className="pick" role="group" aria-label="How much time to show">
          {ranges.map((h) => (
            <button key={h} type="button" aria-pressed={hours === h} onClick={() => choose(h, until)}>
              {h} h
            </button>
          ))}
        </div>
        <div className="pick" role="group" aria-label="When">
          <button type="button" onClick={() => choose(hours, f.start)} aria-label="Earlier">
            ‹
          </button>
          <span>
            {until
              ? `${new Date(f.start * 1000).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}, ${clock(f.start)} to ${clock(f.end)}`
              : 'Now'}
          </span>
          <button
            type="button"
            disabled={!until}
            onClick={() =>
              choose(
                hours,
                f.end + hours * 3600 > Date.now() / 1000 - hours * 900 ? null : f.end + hours * 3600,
              )
            }
            aria-label="Later"
          >
            ›
          </button>
        </div>
        <ul className="key">
          {kinds
            .filter((k) => k !== 'you' || time.some((t) => t[0] === 'you'))
            .map((k) => (
              <li key={k}>
                <i className={'dot k-' + k} />
                {kindWords[k]}
                {k === 'wait' && ' for helpers'}
              </li>
            ))}
        </ul>
      </div>

      {lanes.length > 0 && (
        <div className="floor">
          {groups.map((g) => {
            const mine = lanes.filter((l) => l.group === g),
              helpers = mine.filter((l) => !l.lead),
              big =
                helpers.length <= FEW + 2
                  ? helpers
                  : [...helpers]
                      .sort((a, b) => Number(!!b.now) - Number(!!a.now) || busy(b) - busy(a))
                      .slice(0, FEW)
            const shown = all.includes(g) ? helpers : helpers.filter((l) => big.includes(l)),
              rest = helpers.filter((l) => !shown.includes(l))
            return (
              <div key={g} className="crew">
                {[...mine.filter((l) => l.lead), ...shown].map((l) => {
                  const now = live ? l.now : then(l, moment),
                    begun = l.lead || (l.acts[0]?.[0] ?? 0) < moment,
                    more = open === l.id
                  return (
                    <div
                      key={l.id}
                      className={'lane' + (l.lead ? ' lead' : '') + (now && now[0] !== 'yours' ? '' : ' off')}
                    >
                      <button
                        type="button"
                        className="lane-name"
                        aria-expanded={more}
                        aria-controls={'more-' + l.id}
                        onClick={() => setOpen(more ? null : l.id)}
                      >
                        <span title={l.name}>{l.name}</span>
                        {l.ticket && !l.name.includes(l.ticket) && <small>{l.ticket}</small>}
                        {!l.ticket && l.about && (
                          <small className="about" title={l.about}>
                            {l.about}
                          </small>
                        )}
                      </button>
                      <Track
                        lane={l}
                        start={f.start}
                        end={f.end}
                        at={moment}
                        onPick={(text, x, y) => setTip({ text, x, y })}
                      />
                      <span className="lane-now">
                        {now ? (
                          <>
                            <i
                              className={
                                'dot k-' +
                                (now[0] === 'helpers' ? 'wait' : now[0] === 'yours' ? 'none' : now[0]) +
                                (now[0] !== 'yours' && (live || playing) ? ' at-work' : '')
                              }
                            />
                            <span>{doing(now)}</span>
                          </>
                        ) : (
                          <span>{begun && !l.lead ? 'Done' : ''}</span>
                        )}
                      </span>
                      <span className="lane-tokens">
                        {begun && spent(l, moment) ? compact(spent(l, moment)) : ''}
                      </span>
                      {more && <Details lane={l} at={moment} />}
                    </div>
                  )
                })}
                {rest.length > 0 && (
                  <div className="lane off">
                    <button
                      type="button"
                      className="lane-name"
                      aria-expanded={false}
                      onClick={() => setAll([...all, g])}
                    >
                      <span>{rest.length} smaller helpers</span>
                    </button>
                    <Track
                      lane={together(rest)}
                      start={f.start}
                      end={f.end}
                      at={moment}
                      onPick={(text, x, y) => setTip({ text, x, y })}
                    />
                    <span className="lane-now" />
                    <span className="lane-tokens">
                      {((n) => (n ? compact(n) : ''))(rest.reduce((n, l) => n + spent(l, moment), 0))}
                    </span>
                  </div>
                )}
                {!rest.length && helpers.length > FEW + 2 && (
                  <button
                    type="button"
                    className="plain more"
                    onClick={() => setAll(all.filter((x) => x !== g))}
                  >
                    Show fewer
                  </button>
                )}
              </div>
            )
          })}
          <div className="ticks" aria-hidden="true">
            <div>
              {ticks(f.start, f.end)
                .filter((t) => Math.abs((100 * (t - f.start)) / (f.end - f.start) - place) > 7)
                .map((t) => (
                  <span key={t} style={{ left: (100 * (t - f.start)) / (f.end - f.start) + '%' }}>
                    {clock(t)}
                  </span>
                ))}
            </div>
            <em>New tokens</em>
          </div>
          <div className="needle" aria-hidden="true">
            <i style={{ left: place + '%' }}>
              <b style={{ transform: `translateX(-${place}%)` }}>{live ? 'Now' : clock(moment)}</b>
            </i>
          </div>
        </div>
      )}

      {lanes.length > 0 && (
        <div className="replay">
          <button
            type="button"
            className="go"
            onClick={() => {
              if (!playing && at === null) setAt(f.start)
              setPlaying(!playing)
            }}
          >
            {playing ? 'Pause' : 'Replay'}
          </button>
          <input
            type="range"
            min={0}
            max={1000}
            value={Math.round(10 * place)}
            aria-label="Moment"
            aria-valuetext={clock(moment)}
            onChange={(e) => {
              setPlaying(false)
              setAt(+e.target.value >= 1000 ? null : f.start + (+e.target.value / 1000) * (f.end - f.start))
            }}
          />
          <span>
            {at !== null && (
              <button
                type="button"
                className="plain"
                onClick={() => {
                  setPlaying(false)
                  setAt(null)
                }}
              >
                {until ? 'To the end' : 'Back to now'}
              </button>
            )}
          </span>
        </div>
      )}

      {lanes.length > 0 && (
        <div className="three">
          <Chart
            title="Where time goes"
            empty="Nothing yet"
            rows={time.map(([k, n]) => ({
              key: k,
              name: kindWords[k],
              size: n,
              text: span(n),
              tone: 'k-' + k,
            }))}
          />
          <Chart
            title="Most tokens"
            empty="Nothing yet"
            rows={tokens
              .slice(0, 5)
              .map(({ l, n }) => ({
                key: l.id,
                name:
                  l.name +
                  (l.ticket
                    ? l.name.includes(l.ticket)
                      ? ''
                      : ' ' + l.ticket
                    : l.about
                      ? ', ' + l.about
                      : ''),
                size: n,
                text: compact(n),
              }))}
          />
          <Chart
            title="Run again and again"
            empty="Nothing worth a look"
            rows={runs
              .slice(0, 5)
              .map((r) => ({ key: r.name, name: r.name, size: r.times, text: `${r.times}×`, tone: 'k-run' }))}
          />
        </div>
      )}
      {tip.text && (
        <div className="hint" style={{ left: Math.min(tip.x + 12, innerWidth - 260), top: tip.y + 16 }}>
          {tip.text}
        </div>
      )}
    </>
  )
}
const busy = (l: Lane) => l.acts.reduce((n, a) => n + a[1] - a[0], 0)
/** Many helpers in one row. Where two were at work at once, the later one is drawn. */
function together(lanes: Lane[]): Lane {
  const acts: Lane['acts'] = []
  let until = 0
  for (const [s, e, k, n] of lanes.flatMap((l) => l.acts).sort((a, b) => a[0] - b[0]))
    if (e > until) {
      acts.push([Math.max(s, until), e, k, n])
      until = e
    }
  return { ...lanes[0]!, acts }
}
