import type { Kind, Lane } from '../types'
import { kindWords } from '../words'

export const kinds: Kind[] = ['think', 'write', 'run', 'wait', 'you']

/** What an agent does, in words. */
export function doing(now: Lane['now']) {
  if (!now) return ''
  const [kind, name] = now
  if (kind === 'helpers') return 'Waiting for helpers'
  if (kind === 'yours' || kind === 'you') return 'Waiting for you'
  return kindWords[kind as Kind] + (name ? ' ' + name : '')
}

/** What a lane was doing at a moment of the past. */
export function wasDoing(lane: Lane, at: number): [string, string] | null {
  const act = lane.acts.find(([start, end]) => start <= at && end > at)
  return act ? [act[2], act[3]] : null
}

export function working(lane: Lane, at: number, live: boolean) {
  const now = live ? lane.now : wasDoing(lane, at)
  return !!now && !['yours', 'helpers', 'you'].includes(now[0])
}

/** New tokens up to a moment. */
export const spent = (lane: Lane, at: number) =>
  lane.spent.reduce((sum, [minute, tokens]) => sum + (minute < at ? tokens : 0), 0)

export const busy = (lane: Lane) => lane.acts.reduce((sum, [start, end]) => sum + end - start, 0)

/** Seconds of each kind up to a moment, the most first. */
export function share(lanes: Lane[], at: number) {
  const sums = new Map<Kind, number>()
  for (const [start, end, kind] of lanes.flatMap((lane) => lane.acts))
    if (start < at) sums.set(kind, (sums.get(kind) ?? 0) + Math.min(end, at) - start)
  return [...sums].sort((a, b) => b[1] - a[1])
}

export interface Repeat {
  name: string
  times: number
  seconds: number
  failed: number
}

/** Commands that ran more than once and took at least so many seconds together, the longest first. A command with
 * several scripts counts as one: how its time was shared among them is not known. */
export function repeats(lanes: Lane[], at: number, worth = 0): Repeat[] {
  const found: Repeat[] = []
  let left = lanes
    .flatMap((lane) => lane.runs)
    .filter(([start, , names]) => start < at && names.length)
    .map(([start, seconds, all, failed]) => ({
      names: all.filter((name) => name !== 'a wait loop'),
      failed,
      seconds: Math.min(seconds, at - start),
    }))
    .filter((run) => run.names.length)
  while (left.length) {
    const heavy = new Map<string, number>()
    for (const { names, seconds } of left)
      for (const name of new Set(names)) heavy.set(name, (heavy.get(name) ?? 0) + seconds)
    const [name] = [...heavy].reduce((a, b) => (b[1] > a[1] ? b : a)),
      its = left.filter((run) => run.names.includes(name))
    left = left.filter((run) => !run.names.includes(name))
    found.push({
      name,
      times: its.length,
      seconds: its.reduce((sum, run) => sum + run.seconds, 0),
      failed: its.filter((run) => run.failed).length,
    })
  }
  return found.filter((sum) => sum.times > 1 && sum.seconds >= worth).sort((a, b) => b.seconds - a.seconds)
}

const CELLS = 360 // about two pixels each
export type Block = [start: number, end: number, kind: Kind, name: string]

/** Cuts the time into small cells and gives each the kind that filled most of it, so that a mixed stretch looks mixed
 * at every scale. */
export function blocks(acts: Lane['acts'], start: number, end: number): Block[] {
  const size = (end - start) / CELLS,
    cells = new Map<number, Map<Kind, { sum: number; name: string; longest: number }>>()
  for (const [from, to, kind, name] of acts)
    for (let c = Math.floor(Math.max(from, start) / size); c * size < Math.min(to, end); c++) {
      const seconds = Math.min(to, (c + 1) * size) - Math.max(from, c * size),
        cell = cells.get(c) ?? new Map(),
        old = cell.get(kind) ?? { sum: 0, name, longest: 0 }
      cell.set(kind, {
        sum: old.sum + seconds,
        name: name && seconds > old.longest ? name : old.name,
        longest: Math.max(old.longest, seconds),
      })
      cells.set(c, cell)
    }
  const out: Block[] = []
  for (const [c, cell] of [...cells].sort((a, b) => a[0] - b[0])) {
    const [kind, { name }] = [...cell].sort((a, b) => b[1].sum - a[1].sum)[0]!,
      from = Math.max(c * size, start),
      to = Math.min((c + 1) * size, end),
      last = out[out.length - 1],
      goesOn = last && from - last[1] < size / 2 && last[2] === kind
    if (goesOn && (last[3] === name || !name || !last[3])) {
      last[1] = to
      last[3] ||= name
    } else out.push([from, to, kind, name])
  }
  return out
}

/** Many helpers in one row. Where two were at work at once, the later one is drawn. */
export function together(lanes: Lane[]): Lane {
  const acts: Lane['acts'] = []
  let until = 0
  for (const [start, end, kind, name] of lanes.flatMap((lane) => lane.acts).sort((a, b) => a[0] - b[0]))
    if (end > until) {
      acts.push([Math.max(start, until), end, kind, name])
      until = end
    }
  return { ...lanes[0]!, acts }
}

/** Round moments to mark, at most seven, not too near to either end. */
export function ticks(start: number, end: number) {
  const whole = end - start,
    step = [600, 1200, 1800, 3600, 7200, 14400].find((seconds) => whole / seconds <= 7) ?? 14400,
    shift = new Date(start * 1000).getTimezoneOffset() * 60,
    out: number[] = []
  for (let at = Math.ceil((start - shift) / step) * step + shift; at < end; at += step)
    if (at - start > whole / 40 && end - at > whole / 12) out.push(at)
  return out
}
