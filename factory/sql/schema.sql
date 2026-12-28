-- What the agents' records say. The importer owns every table here except the last three, which belong to the reader.
-- Foreign keys are checked at commit, so an import can write the tables in any order.

CREATE TABLE IF NOT EXISTS tickets (
  id           text PRIMARY KEY CHECK (id ~ '^[A-Z]+-[0-9]+$'),
  title        text NOT NULL,
  status       text NOT NULL,
  main_status  text,                       -- what the main branch says, when a worktree has a newer copy
  about        text,                       -- what it is for, in its own words
  waits        text,                       -- what it says about standing still
  assigned     text,
  mine         boolean NOT NULL,           -- false for a pull request of somebody else
  reviewer     text,
  file_changed timestamptz,
  source       text NOT NULL);

-- One turn of one agent: a build, an automatic check or a review.
CREATE TABLE IF NOT EXISTS attempts (
  id         text PRIMARY KEY,
  ticket_id  text NOT NULL REFERENCES tickets DEFERRABLE INITIALLY DEFERRED,
  role       text NOT NULL CHECK (role IN ('build', 'check', 'review')),
  actor      text,
  round      integer,
  started_at timestamptz,
  ended_at   timestamptz,
  day        date,                       -- on this PC's calendar
  day_only   boolean NOT NULL DEFAULT false,  -- only the date was written down
  outcome    text CHECK (outcome IN ('approved', 'changes needed', 'no clear verdict', 'skipped', 'passed', 'failed', 'handed over', 'blocked')),
  source     text NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_by_ticket ON attempts (ticket_id, ended_at);

CREATE TABLE IF NOT EXISTS findings (
  id         text PRIMARY KEY,
  attempt_id text NOT NULL REFERENCES attempts DEFERRABLE INITIALLY DEFERRED,
  position   integer NOT NULL,
  name       text,
  summary    text NOT NULL,
  suggested_cause text,
  suggested_topic text,
  suggested_from text);                  -- 'claude', or 'same name': another finding of that name has this reason
CREATE INDEX IF NOT EXISTS findings_by_attempt ON findings (attempt_id);

CREATE TABLE IF NOT EXISTS check_results (
  attempt_id text NOT NULL REFERENCES attempts DEFERRABLE INITIALLY DEFERRED,
  suite      text NOT NULL,
  passed     boolean NOT NULL,
  seconds    real,
  reason     text,
  PRIMARY KEY (attempt_id, suite));

CREATE TABLE IF NOT EXISTS commits (
  sha       text NOT NULL,
  ticket_id text NOT NULL REFERENCES tickets DEFERRABLE INITIALLY DEFERRED,
  at        timestamptz NOT NULL,
  subject   text NOT NULL,
  is_merge  boolean NOT NULL,
  PRIMARY KEY (ticket_id, sha));

-- One agent's conversation. ticket_id is empty when the work was shared or could not be matched; matched_by says why.
CREATE TABLE IF NOT EXISTS sessions (
  id         text PRIMARY KEY,
  tool       text NOT NULL CHECK (tool IN ('codex', 'claude', 'agy')),
  ticket_id  text REFERENCES tickets DEFERRABLE INITIALLY DEFERRED,
  attempt_id text REFERENCES attempts DEFERRABLE INITIALLY DEFERRED,
  parent     text REFERENCES sessions DEFERRABLE INITIALLY DEFERRED,   -- the agent that started it
  agent      text NOT NULL,
  goal       text,                        -- the title of its conversation
  work       text NOT NULL CHECK (work IN ('build', 'review', 'coordinate', 'unknown')),
  model      text,
  started_at timestamptz NOT NULL,
  last_active timestamptz NOT NULL,        -- the last time it used tokens
  finished   boolean NOT NULL,             -- its log says that the turn is over
  behind      timestamptz,                -- until when something is expected to run in its background
  matched_by text NOT NULL,
  folder     text);                      -- where it worked, when that folder belongs to no ticket
CREATE INDEX IF NOT EXISTS sessions_by_ticket ON sessions (ticket_id);

-- What a session was doing from moment to moment. Inside a turn there are no gaps; between turns it waited for a person or a helper.
CREATE TABLE IF NOT EXISTS activity (
  session_id text NOT NULL REFERENCES sessions DEFERRABLE INITIALLY DEFERRED,
  started_at timestamptz NOT NULL,
  day        date NOT NULL,               -- on this PC's calendar
  seconds    integer NOT NULL CHECK (seconds > 0),
  kind       text NOT NULL CHECK (kind IN ('think', 'write', 'run', 'wait', 'you')),
  name       text NOT NULL,               -- the file written or the script run, empty when unknown
  place      text NOT NULL,               -- the folder it had last worked in
  PRIMARY KEY (session_id, started_at));
CREATE INDEX IF NOT EXISTS activity_by_day ON activity (day);

-- Time with the ticket it went to, by the same rule as the tokens in "used".
CREATE OR REPLACE VIEW worked AS SELECT a.*, s.tool, s.work, t.id AS ticket_id FROM activity a JOIN sessions s ON s.id = a.session_id LEFT JOIN tickets t ON t.id = coalesce(s.ticket_id, nullif(a.place, ''));

-- Every command that runs something with a name, short ones too. How its time was shared among several scripts is not known.
CREATE TABLE IF NOT EXISTS runs (
  session_id text NOT NULL REFERENCES sessions DEFERRABLE INITIALLY DEFERRED,
  started_at timestamptz NOT NULL,
  day        date NOT NULL,
  number     integer NOT NULL,
  seconds    integer NOT NULL CHECK (seconds >= 0),
  names      text[] NOT NULL,
  failed     boolean,                     -- none when the log does not say
  again      boolean NOT NULL,            -- the same agent had just run all of it, and no file was edited since
  behind     boolean NOT NULL,            -- it ran in the background
  held       integer NOT NULL CHECK (held BETWEEN 0 AND seconds),  -- so long the agent did nothing but wait for it; two at once share it
  said       text,                        -- what the agent called it
  error      text,                        -- the last error it told, when it failed
  PRIMARY KEY (session_id, number));

CREATE TABLE IF NOT EXISTS session_days (
  session_id text NOT NULL REFERENCES sessions DEFERRABLE INITIALLY DEFERRED,
  day        date NOT NULL,
  new_input  bigint NOT NULL CHECK (new_input >= 0),
  reused_input bigint NOT NULL CHECK (reused_input >= 0),
  output     bigint NOT NULL CHECK (output >= 0),
  dollars    double precision NOT NULL,       -- at the makers' API prices
  unpriced   bigint NOT NULL,                 -- tokens of models without a known price
  place      text NOT NULL DEFAULT '',      -- the part of a shared conversation that went to one ticket, or to a folder without one; empty for the rest
  PRIMARY KEY (session_id, day, place));

-- The same by model, which can change within a conversation.
CREATE TABLE IF NOT EXISTS model_days (
  session_id text NOT NULL REFERENCES sessions DEFERRABLE INITIALLY DEFERRED,
  day        date NOT NULL,
  model      text NOT NULL,
  new_input  bigint NOT NULL,
  reused_input bigint NOT NULL,
  output     bigint NOT NULL,
  dollars    double precision NOT NULL,
  unpriced   bigint NOT NULL,
  PRIMARY KEY (session_id, day, model));

-- Tokens with the ticket they went to: the session's own, or for a shared conversation the one whose folder it last worked in.
CREATE OR REPLACE VIEW used AS SELECT s.id AS session_id, s.tool, s.work, t.id AS ticket_id, CASE WHEN t.id IS NULL THEN coalesce(s.folder, nullif(d.place, '')) END AS folder, d.day, d.new_input, d.reused_input, d.output, d.dollars, d.unpriced
  FROM session_days d JOIN sessions s ON s.id = d.session_id LEFT JOIN tickets t ON t.id = coalesce(s.ticket_id, nullif(d.place, ''));

-- How much of a usage limit was used, one row for each step. Codex writes it down all the time; Claude only when the limit is reached.
CREATE TABLE IF NOT EXISTS limits (
  tool      text NOT NULL,
  minutes   integer NOT NULL,             -- how long the limit's window is: 300 is five hours, 10080 a week
  resets_at timestamptz NOT NULL,
  used      real NOT NULL,                -- percent
  at        timestamptz NOT NULL,         -- first seen at this percentage
  seen      timestamptz NOT NULL,         -- last seen at it
  PRIMARY KEY (tool, minutes, resets_at, used));

-- The newest of each limit, and when it runs out at the pace of the last day. A window starts empty, so its start is a measurement too.
CREATE OR REPLACE VIEW limits_now AS
WITH newest AS (SELECT DISTINCT ON (tool, minutes) * FROM limits ORDER BY tool, minutes, seen DESC, used DESC),
since AS (SELECT n.*, greatest(n.seen - interval '1 day', n.resets_at - n.minutes * interval '1 minute') AS began,
    coalesce((SELECT max(p.used) FROM limits p WHERE (p.tool, p.minutes, p.resets_at) = (n.tool, n.minutes, n.resets_at) AND p.at <= n.seen - interval '1 day'), 0) AS then_used FROM newest n)
SELECT tool, minutes, used, resets_at, seen,
  CASE WHEN tool = 'codex' AND used < 100 AND used > then_used AND seen - began > interval '6 hours' THEN seen + (100 - used) / (used - then_used) * (seen - began) END AS runs_out FROM since;

-- What the work in a folder without a ticket is called, from the headings of STATE.md. Only folders with a sure match are here.
CREATE TABLE IF NOT EXISTS folder_names (folder text PRIMARY KEY, name text NOT NULL);

CREATE TABLE IF NOT EXISTS notes (name text PRIMARY KEY, text text NOT NULL, at timestamptz);

-- How far each session log has been read, so a refresh reads only what is new.
CREATE TABLE IF NOT EXISTS log_positions (path text PRIMARY KEY, position bigint NOT NULL, state jsonb NOT NULL);

CREATE TABLE IF NOT EXISTS imports (id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, started_at timestamptz NOT NULL, seconds real NOT NULL, changed integer NOT NULL, project text NOT NULL);

-- The reader's own judgement of why a review sent work back. Never touched by an import, and stronger than a suggestion.
CREATE TABLE IF NOT EXISTS cause_labels (
  finding_id text PRIMARY KEY,
  cause      text NOT NULL,             -- the server allows only the known reasons
  set_at     timestamptz NOT NULL DEFAULT now());

-- What the reader changed in the way of working, to compare the time before and after it.
CREATE TABLE IF NOT EXISTS changes (id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, day date NOT NULL, text text NOT NULL);

-- Alerts the reader hid. One comes back when it gets worse than it was then.
CREATE TABLE IF NOT EXISTS hidden_alerts (key text PRIMARY KEY, level bigint NOT NULL);
