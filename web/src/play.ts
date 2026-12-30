import type { Floor, Kind, Lane, Step } from './types'

/** What goes on in the online demo, so that a visitor sees agents work and not a picture. It begins again at the end. */
export const LENGTH = 72 // seconds

interface Beat {
  at: number // seconds after the start
  who: string // id of the lane
  now: Lane['now'] // null: it is done
  said?: string
  answered?: string // what the person says to the last question
}

const ASKS = 'Shall the season price replace the day price, or stand beside it?'
const BEATS: Beat[] = [
  { at: 8, who: 'claude:chat', now: ['write', 'Timetable.tsx'] },
  { at: 14, who: 'crew5', now: ['think', ''], said: 'The holiday timetable passes every check.' },
  {
    at: 20,
    who: 'crew4',
    now: ['write', 'SeatMap.tsx'],
    said: 'Fixed: taken seats show as taken.',
  },
  { at: 26, who: 'crew5', now: null },
  { at: 27, who: 'crew', now: ['write', 'piers.sql'], said: 'The holiday timetable is in.' },
  { at: 33, who: 'claude:chat', now: ['you', ''], said: ASKS },
  { at: 40, who: 'crew4', now: null },
  { at: 41, who: 'review', now: ['think', ''], said: 'I check the seat map and the timetable.' },
  { at: 42, who: 'crew', now: ['run', 'check.py'], said: 'Both are in. A reviewer looks at them now.' },
  {
    at: 50,
    who: 'claude:chat',
    now: ['write', 'booking.py'],
    answered: 'beside it',
    said: 'I put it beside it.',
  },
  { at: 56, who: 'review', now: ['run', 'test_seat_map.py'] },
  { at: 64, who: 'review', now: null },
  { at: 65, who: 'crew', now: ['think', ''], said: 'The reviewer approved both.' },
]

/** The floor so many seconds after the start. In it, begin is the moment of the start. */
export function play(floor: Floor, begin: number, seconds: number): Floor {
  let lanes = floor.lanes
  for (const beat of BEATS.filter(({ at }) => at <= seconds)) {
    if (!lanes.some(({ id }) => id === beat.who)) lanes = join(lanes, beat.who, begin + beat.at)
    lanes = lanes.map((lane) => (lane.id === beat.who ? turn(lane, beat, begin + beat.at, floor.end) : lane))
  }
  return { ...floor, lanes }
}

function turn(lane: Lane, beat: Beat, at: number, end: number): Lane {
  const { now, said, answered } = beat,
    talk = lane.talk ?? { asked: null, said: null, steps: [] },
    before = talk.steps.map((step): Step => (step.open ? { ...step, open: false, failed: false } : step)),
    acts = lane.acts.map((act, i): Lane['acts'][number] =>
      i === lane.acts.length - 1 ? [act[0], Math.min(act[1], at), act[2], act[3]] : act,
    ),
    makes = now && (now[0] === 'write' || now[0] === 'run') ? (now[0] as 'write' | 'run') : null
  return {
    ...lane,
    now,
    since: at,
    trouble: null,
    turn: answered ? at : lane.turn,
    last: makes ? [makes, now![1]] : lane.last,
    acts: now ? [...acts, [at, end, now[0] as Kind, now[1]]] : acts,
    talk: {
      asked: answered ? { at, text: answered, to: talk.said?.text ?? null } : talk.asked,
      said: said ? { at, text: said } : talk.said,
      steps: makes
        ? [...before, { at, kind: makes, text: now![1], times: 1, failed: null, open: true }]
        : before,
    },
  }
}

/** A new helper of Codex, below its other helpers. */
function join(lanes: Lane[], id: string, at: number): Lane[] {
  const last = lanes.findLastIndex(({ group }) => group === 'crew'),
    task = 'Review the seat map and the timetable',
    lane: Lane = {
      ...lanes[last]!,
      id,
      name: 'Reviewer',
      lead: false,
      ticket: null,
      goal: null,
      step: null,
      note: null,
      last: null,
      round: null,
      acts: [],
      runs: [],
      spent: [],
      turn: at,
      task,
      talk: null,
    }
  return lanes.toSpliced(last + 1, 0, lane)
}
