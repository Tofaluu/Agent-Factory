import type { Attempt, Cause, State, Tool, Trouble } from './types'

export const commandName = ({ chain, script }: { chain: boolean; script: string }) =>
  chain ? `Chains with ${script}` : script
/** A file by its last folder and name. */
export const shortTopic = (topic: string) => (isFile(topic) ? topic.split('/').slice(-2).join('/') : topic)
export const commandPage = (name: string) => '#/command/' + encodeURIComponent(name)
/** Comments on GitHub are grouped by the file they are about. */
export const isFile = (topic: string) => /\.\w+$/.test(topic)
export const stateWords: Record<State, string> = {
  'needs you': 'Needs you',
  running: 'Running',
  'sent back': 'Sent back',
  approved: 'Approved, not merged',
  'waiting for review': 'Waiting for review',
  'in progress': 'In progress',
  blocked: 'Blocked',
  quiet: 'Quiet',
  'set aside': 'Set aside',
  'not started': 'Not started',
  done: 'Done',
}
export const stateTone: Partial<Record<State, string>> = {
  'needs you': 'you',
  'sent back': 'bad',
  blocked: 'bad',
  approved: 'good',
  done: 'good',
}
export const causeWords: Record<Cause, string> = {
  missing_proof: 'Proof that it works missing',
  bug: 'Bug in the work',
  unclear_ticket: 'Unclear or impossible ticket',
  missing_test: 'Missing or weak test',
  regression: 'A fix broke something else',
  environment: 'Tools or test setup',
  scope: 'Outside the ticket',
  paperwork: 'Notes or records wrong',
}
export const kindWords = {
  think: 'Thinking',
  write: 'Writing',
  run: 'Running',
  wait: 'Waiting',
  you: 'Asking you',
}
export const toolWords = { codex: 'Codex', claude: 'Claude', agy: 'Antigravity' }

/** Beside a running command its name is already there. */
export function troubleWords({ kind, name, times }: Trouble, withName = false) {
  if (kind === 'failing')
    return withName ? `${name} failed ${times} times in a row` : `Failed ${times} times in a row`
  if (kind === 'slow')
    return withName ? `${name} takes ${times} times longer than usual` : `${times}× longer than usual`
  return `${withName ? 'no' : 'No'} sign of life for ${times} min`
}

const doing: Record<string, string> = { coordinate: 'coordinating', build: 'building', review: 'reviewing' }
export const jobOf = (work: string, ticket: string | null) =>
  doing[work] ?? (ticket ? 'working on' : 'work without a ticket')

export const plural = (n: number, one: string, many = one + 's') =>
  `${n.toLocaleString()} ${n === 1 ? one : many}`
export const compact = (n: number) =>
  new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(n)
export const money = (n: number) =>
  n >= 100 ? '$' + Math.round(n).toLocaleString('en') : n >= 0.01 || !n ? '$' + n.toFixed(2) : 'under $0.01'
/** What people call a conversation or helper. */
export const called = (s: {
  tool: Tool
  agent: string
  goal: string | null
  ticket_id: string | null
  started_at: string
}) =>
  s.goal ??
  (s.agent !== s.tool
    ? s.agent.replaceAll('_', ' ')
    : (s.ticket_id ?? `${toolWords[s.tool]} from ${shortDay(s.started_at)}`))
export const sessionPage = (id: string) => '#/s/' + encodeURIComponent(id)
export const percent = (part: number, whole: number) => (whole ? Math.round((100 * part) / whole) : 0) + '%'
/** A bare day stays that day; a moment is shown on this PC's calendar, not on the UTC one. */
export const shortDay = (iso: string) =>
  new Date(iso.length > 10 ? iso : iso + 'T12:00').toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: iso.slice(0, 4) === String(new Date().getFullYear()) ? undefined : 'numeric',
  })

export const clock = (seconds: number) =>
  new Date(seconds * 1000).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
export function span(seconds: number) {
  if (seconds < 60) return Math.round(seconds) + ' s'
  const minutes = Math.round(seconds / 60)
  return minutes < 60
    ? minutes + ' min'
    : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ''}`
}

export function when(iso: string | null, dayOnly = false) {
  if (!iso) return 'time not recorded'
  return new Date(iso).toLocaleString(
    undefined,
    dayOnly
      ? { month: 'short', day: 'numeric' }
      : { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' },
  )
}
export function lasted(iso: string) {
  const minutes = Math.max(0, (Date.now() - Date.parse(iso)) / 60000)
  if (minutes < 1) return 'less than a minute'
  if (minutes < 60) return plural(Math.floor(minutes), 'minute')
  return minutes < 1440 ? plural(Math.floor(minutes / 60), 'hour') : plural(Math.floor(minutes / 1440), 'day')
}
export const ago = (iso: string | null) =>
  iso ? (Date.now() - Date.parse(iso) < 60000 ? 'just now' : lasted(iso) + ' ago') : 'no activity recorded'
export function took(a: Attempt) {
  if (!a.started_at || !a.ended_at || a.day_only) return ''
  const minutes = Math.round((Date.parse(a.ended_at) - Date.parse(a.started_at)) / 60000)
  return minutes > 0 && minutes < 1440 ? `, took ${minutes} min` : ''
}

/** The first letter as a capital. */
export const upper = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** The first sentence, or all of a text without one. A very short start, such as "Yes.", takes the next with it. */
export function firstSentence(text: string) {
  const end = /[.!?…](?=["”’)]?\s)/g
  for (let hit = end.exec(text); hit; hit = end.exec(text))
    if (hit.index >= 15) return text.slice(0, hit.index + 1)
  return text
}
