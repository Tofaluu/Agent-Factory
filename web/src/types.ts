// The shapes the server answers with. Times are ISO strings.
export type State =
  | 'needs you'
  | 'running'
  | 'sent back'
  | 'approved'
  | 'waiting for review'
  | 'in progress'
  | 'blocked'
  | 'quiet'
  | 'set aside'
  | 'not started'
  | 'done'
export type Cause =
  | 'unclear_ticket'
  | 'bug'
  | 'missing_test'
  | 'regression'
  | 'environment'
  | 'scope'
  | 'paperwork'
  | 'missing_proof'

export interface Ticket {
  id: string
  title: string
  link: string | null // on GitHub
  only_commits: boolean // it has no file, so nothing else is known of it
  status: string
  main_status: string | null
  about: string | null // what it is for, in its own words
  waits: string | null // what it says about standing still
  assigned: string | null
  reviewer: string | null
  state: State
  disagrees: boolean
  last_seen: string | null
  first_commit: string | null
  merged_at: string | null
  reviews: number
  sent_back: number
  running_id: string | null
  running_role: string | null
  running_actor: string | null
  running_since: string | null
}
export interface Agent {
  tool: Tool
  agent: string
  work: string
  model: string | null
  ticket_id: string | null
  folder: string | null
  started_at: string
  last_active: string
}
export interface Turn {
  id: string
  tool: Tool
  folder: string | null
  model: string | null
  started_at: string
  last_active: string
  state: 'working' | 'yours' | 'silent'
}
export type Kind = 'think' | 'write' | 'run' | 'wait' | 'you'
/** Moments are seconds since 1970. An act: start, end, kind, file or script. A run: start, seconds, scripts, whether it failed. Spent: minute, tokens. */
export interface Lane {
  last: [Kind, string] | null // the last file or script with a name
  id: string
  name: string
  tool: Tool
  lead: boolean
  group: string
  ticket: string | null
  folder: string | null
  about: string | null
  goal: string | null
  step: [now: string, done: number, of: number] | null
  note: string | null // what it says it is doing
  round: number | null
  trouble: Trouble | null
  jobs: number
  acts: [number, number, Kind, string, string?][]
  runs: [number, number, string[], boolean | null][]
  spent: [number, number][]
  now: [string, string] | null
  since: number | null
  turn: number | null // when it began with this
  task: string | null // what a helper was asked to do
  talk: Talk | null // only of agents at work
}
/** What an agent was asked, what it last said, and what it did since. */
export interface Talk {
  asked: { at: number; text: string; to: string | null } | null // to: the question that a short answer belongs to
  said: { at: number; text: string } | null
  steps: Step[]
}
export interface Step {
  at: number
  kind: 'read' | 'write' | 'run' | 'code' | 'own' | 'said' | 'helper' | 'web'
  text: string
  times: number
  failed: boolean | null
  open: boolean // not over yet
}
/** failing: so many times in a row. slow: so many times longer than usual. quiet: for so many minutes. */
export interface Trouble {
  kind: 'failing' | 'slow' | 'quiet'
  name: string
  times: number
}
export interface Command {
  name: string
  times: number
  seconds: number // so long agents waited for it
  known: number
  failed: number
  failed_seconds: number
  script: string
  chain: boolean // several scripts, and none of them explains the time
  loop: number // how many of them also wait in a loop
  alone: number | null // seconds that the script takes by itself
  again: number // the same agent had just run it, and no edit was recorded since
  again_seconds: number
  behind: number // so many ran in the background
  alongside: number // seconds of those in which the agent went on with something else
}
/** A ticket's or an agent's part of a command's time. */
export interface Share {
  name: string | null // none for a rest
  rest?: 'none' | 'small'
  times: number
  seconds: number
  failed: number
  ticket?: string | null
  title?: string | null
  tool?: Tool
}
export interface CommandDetail extends Command {
  usual: number
  together: Share[]
  longest: number
  tickets: Share[]
  agents: Share[]
  purposes: Share[] // what the agents called these commands
  errors: Failure[]
}
export interface Failure {
  name: string | null // none when the log does not tell
  times: number
  example: string | null
}
export type Conclusion =
  | {
      kind: 'again'
      id: string
      reviews: number
      sent_back: number
      topic: string | null
      came_back: number | null
      seconds: number // in the days shown
      in_all: number
    }
  | ({ kind: 'slow'; ticket: Share | null; purpose: Share | null } & Command)
  | ({ kind: 'failing'; error: Failure | null; by: Share | null } & Command)
export interface Floor {
  start: number
  end: number
  now: boolean
  lanes: Lane[]
}
export interface Limit {
  tool: Tool
  minutes: number
  used: number
  resets_at: string
  seen: string
  runs_out: string | null
}
export interface Alert {
  key: string
  kind: 'owner' | 'limit' | 'loop' | 'unmerged' | 'slow' | 'check' | 'conversation' | 'quiet'
  about: string | null
  title: string | null
  level: number
  detail: string | null
  amount: number | null
  at: string | null
}
/** Since the last visit, in seconds since 1970: tickets by what happened to them. */
export interface Away {
  since: number
  tokens: number
  waiting: string[]
  merged: string[]
  sent_back: string[]
  started: string[]
}
export interface Now {
  tickets: Ticket[]
  away: Away | null
  agents: Agent[]
  turns: Turn[]
  untracked: { name: string; sessions: number; last_active: string; agents: string[]; helpers: number }[]
  limits: Limit[]
  notify: boolean | null
  attention: Alert[]
  hidden: number
  project: string | null
  searched: string[] | null
  demo: boolean
  note: Partial<Record<'Wave' | 'Status' | 'Remaining' | 'Blockers', string>>
  note_at: string | null
  imported_at: string | null
  problem: string
  unread: number // lines in new logs that the app does not understand
  reading_github: boolean // for the first time
}

export interface Finding {
  id: string
  name: string | null
  summary: string
  topic: string | null
  cause: Cause | null
  yours: boolean
  suggested_from: 'claude' | 'same name' | null
}
export interface Open extends Finding {
  ticket_id: string
  title: string
  day: string
}
export interface Attempt {
  id: string
  role: 'build' | 'check' | 'review'
  actor: string | null
  round: number | null
  started_at: string | null
  ended_at: string | null
  day_only: boolean
  outcome:
    | 'approved'
    | 'changes needed'
    | 'no clear verdict'
    | 'skipped'
    | 'passed'
    | 'failed'
    | 'handed over'
    | 'blocked'
    | null
  findings: Finding[]
  failed: { suite: string; reason: string | null }[]
}
export interface Tokens {
  new_input: number
  reused_input: number
  output: number
  dollars: number // at the makers' API prices
  unpriced: number // tokens of models without a known price
}
export type Tool = 'codex' | 'claude' | 'agy'
export interface Story {
  ticket: Ticket
  attempts: Attempt[]
  commits: { sha: string; at: string; subject: string; is_merge: boolean }[]
  repeats: { topic: string; reviews: number }[]
  tokens: (Tokens & { tool: Tool; work: string; sessions: number })[]
  time: { kind: Kind; seconds: number }[]
  cost: string | null
}
export interface Patterns {
  weeks: { week: string; tickets: number; at_once: number }[]
  rounds: { reviews: number; tickets: number; ids: string[] }[]
  causes: { cause: Cause | 'none'; findings: number; tickets: number; yours: number; guessed: number }[]
  repeats: { id: string; title: string; topic: string; reviews: number; of_reviews: number; last: string }[]
  builders: { builder: string; tickets: number; at_once: number }[]
  gaps: { unclear: number; clear: number }[]
  checks: { suite: string; failures: number; runs: number; timeouts: number; usual_seconds: number | null }[]
}
export interface Times {
  days: { day: string; kind: Kind; seconds: number }[]
  unnamed: number // seconds of commands without a name
  runs: (Command & { purpose: Share | null })[] // purpose: what agents ran it for longest
  tickets: { id: string; title: string; seconds: number; kinds: Partial<Record<Kind, number>> }[]
  projects: { id: string; seconds: number; kinds: Partial<Record<Kind, number>> }[]
}
export interface Change {
  id: number
  day: string
  text: string
}
export interface Measure {
  key: 'at_once' | 'reviews' | 'hours' | 'tokens'
  before: number | null
  after: number | null
  n_before: number
  n_after: number
  verdict: 'better' | 'worse' | 'unclear' | 'too few'
}
export interface Compared {
  measures: Measure[]
  finished: [number, number]
  tokens: [number, number]
  first_day: string | null
  causes: { cause: Cause | 'none'; before: number; after: number }[]
}
export interface Costs {
  models: (Tokens & { tool: Tool; model: string })[]
  days: (Tokens & { day: string; tool: Tool })[]
  work: (Tokens & { tool: Tool; work: string; sessions: number })[]
  folders: (Tokens & { folder: string; name: string | null; folders: number; sessions: number })[]
  tickets: (Tokens & {
    id: string
    title: string
    review_input: number
    review_dollars: number
    reviews: number
  })[]
  sessions: (Tokens & {
    id: string
    tool: Tool
    agent: string
    goal: string | null
    work: string
    model: string | null
    ticket_id: string | null
    started_at: string
    last_day: string
  })[]
}
/** One conversation or helper. */
export interface Session extends Tokens {
  id: string
  tool: Tool
  agent: string
  goal: string | null
  work: string
  model: string | null
  folder: string | null
  started_at: string
  last_active: string
  ticket_id: string | null
  title: string | null
  parent: string | null
  parent_name: string | null
  time: { kind: Kind; seconds: number }[]
  files: { name: string; times: number }[]
  runs: { name: string; times: number; seconds: number; failed: number }[]
  tickets: (Tokens & { id: string | null; title: string | null; folder: string | null })[]
  helpers: (Tokens & {
    id: string
    tool: Tool
    agent: string
    goal: string | null
    ticket_id: string | null
    started_at: string
  })[]
}
/** Everything that the search looks through. */
export interface Names {
  sessions: {
    id: string
    tool: Tool
    agent: string
    goal: string | null
    ticket_id: string | null
    folder: string | null
    started_at: string
  }[]
  files: { name: string; times: number; last: string; tickets: string[] }[]
  problems: { id: string; summary: string; topic: string | null; ticket_id: string; day: string | null }[]
  commands: Command[]
}
