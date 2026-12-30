import { LENGTH, play } from './play'
import type { Compared, Floor, Lane, Now } from './types'

/** The online demo has no server. It answers from one file with the answers of a made-up project, moved in time so that
 * they end now. */
export const ONLINE = import.meta.env.MODE === 'online'
export const CODE = 'https://github.com/Tofaluu/Agent-Factory'

interface Answers {
  at: number // when the answers were taken, in seconds since 1970
  today: string // the day it was then
  paths: Record<string, unknown>
  compared: Record<string, Compared> // by the days before today: first and last of each period
}
let kept: Promise<Answers & { moved: number; days: number }> | null = null

const DAY = 864e5
const noon = (day: string) => Date.parse(day + 'T12:00Z')
const today = () => {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

async function load() {
  const answers = (await (await fetch('answers.json')).json()) as Answers
  const moved = Math.round(Date.now() / 1000) - answers.at,
    days = Math.round((noon(today()) - noon(answers.today)) / DAY)
  return { ...answers, moved, days, paths: move(answers.paths, moved, days) as Answers['paths'] }
}

/** Dates and times are the only texts of these forms. Moments as numbers are only in the live answer. */
function move(value: unknown, seconds: number, days: number): unknown {
  if (typeof value === 'string') {
    if (/^\d{4}-\d\d-\d\d$/.test(value)) return new Date(noon(value) + days * DAY).toISOString().slice(0, 10)
    if (/^\d{4}-\d\d-\d\dT\d\d:/.test(value))
      return new Date(Date.parse(value) + seconds * 1000).toISOString()
    return value
  }
  if (Array.isArray(value)) return value.map((one) => move(one, seconds, days))
  if (value && typeof value === 'object')
    return Object.fromEntries(Object.entries(value).map(([key, one]) => [key, move(one, seconds, days)]))
  return value
}

export async function answer(path: string, options?: RequestInit): Promise<unknown> {
  kept ??= load()
  const { paths, compared, at, moved } = await kept,
    [name, query] = path.split('?') as [string, string | undefined],
    asked = new URLSearchParams(query)
  if (options?.method && options.method !== 'GET') {
    if (name === '/api/visit') return { ok: true }
    throw new Error('The online demo cannot save anything.')
  }
  if (name === '/api/now') return { ...(paths[name] as Now), imported_at: new Date().toISOString() }
  if (name === '/api/live') {
    const now = Math.floor(Date.now() / 1000),
      until = Math.min(Number(asked.get('end')) || now, now),
      // The scene plays from its start again and again, and everything before it moves along.
      seconds = until === now ? (now - at - moved) % LENGTH : 0,
      begin = until === now ? now - seconds : at + moved
    const floor = clip(
      paths[name] as Floor,
      at,
      begin - at,
      until - Number(asked.get('hours')) * 3600,
      until,
      until === now,
    )
    return until === now ? play(floor, begin, seconds) : floor
  }
  if (name === '/api/compare') {
    const back = ['before_from', 'before_to', 'after_from', 'after_to'].map((key) =>
      Math.round((noon(today()) - noon(asked.get(key)!)) / DAY),
    )
    const found = compared[back.join()]
    if (!found) throw new Error('The online demo has only this week and the noted change to compare.')
    return found
  }
  if (name === '/api/command' && !(path in paths))
    throw new Error('The online demo has only the biggest commands.')
  if (!(path in paths)) throw new Error('That is not in the online demo.')
  return paths[path]
}

/** The part of the last day that was asked for. What was going on when the answers were taken still goes on. */
function clip(floor: Floor, taken: number, moved: number, start: number, end: number, now: boolean): Floor {
  const lanes: Lane[] = floor.lanes.map((lane) => ({
    ...lane,
    acts: lane.acts
      .map(([from, to, ...rest]): Lane['acts'][number] => [
        Math.max(start, from + moved),
        Math.min(end, lane.now && to >= taken - 2 ? end : to + moved),
        ...rest,
      ])
      .filter(([from, to]) => to > from),
    runs: lane.runs
      .map(([from, ...rest]): Lane['runs'][number] => [from + moved, ...rest])
      .filter(([from]) => from >= start && from < end),
    spent: lane.spent
      .map(([minute, tokens]): [number, number] => [minute + moved, tokens])
      .filter(([minute]) => minute >= start && minute < end),
    now: now ? lane.now : null,
    trouble: now ? lane.trouble : null,
    since: lane.since && lane.since + moved,
    turn: lane.turn && lane.turn + moved,
    talk: lane.talk && {
      asked: lane.talk.asked && { ...lane.talk.asked, at: lane.talk.asked.at + moved },
      said: lane.talk.said && { ...lane.talk.said, at: lane.talk.said.at + moved },
      steps: lane.talk.steps.map((step) => ({ ...step, at: step.at + moved })),
    },
  }))
  const busy = new Set(lanes.filter((lane) => lane.acts.length).map((lane) => lane.group))
  return {
    start,
    end,
    now,
    lanes: lanes.filter((lane) => lane.acts.length || (lane.lead && busy.has(lane.group))),
  }
}
