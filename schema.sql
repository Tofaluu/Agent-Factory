-- One row per thing that happened. Every row says which file or commit it came from.
CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, title TEXT, status TEXT, assigned TEXT, reviewer TEXT, source TEXT,
  main_status TEXT, file_changed TEXT);
CREATE TABLE IF NOT EXISTS attempts (            -- one turn of one agent: a build, a check or a review
  id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES tickets(id), role TEXT NOT NULL, actor TEXT, round INTEGER,
  started_at TEXT, ended_at TEXT, outcome TEXT, detail TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS findings (
  id TEXT PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES attempts(id), name TEXT, summary TEXT,
  topic TEXT, cause TEXT, cause_by TEXT);
CREATE TABLE IF NOT EXISTS check_results (
  attempt_id TEXT NOT NULL REFERENCES attempts(id), suite TEXT, passed INTEGER, seconds REAL, reason TEXT, PRIMARY KEY (attempt_id, suite));
CREATE TABLE IF NOT EXISTS commits (sha TEXT, ticket_id TEXT NOT NULL REFERENCES tickets(id), at TEXT, subject TEXT, is_merge INTEGER,
  PRIMARY KEY (sha, ticket_id));
CREATE TABLE IF NOT EXISTS token_usage (         -- one row per Codex session; uncached input, cached input and output
  session_id TEXT PRIMARY KEY, ticket_id TEXT REFERENCES tickets(id), agent TEXT, model TEXT, started_at TEXT, role TEXT, attempt_id TEXT,
  uncached INTEGER, cached INTEGER, output INTEGER, matched_by TEXT, parent_session TEXT);
CREATE TABLE IF NOT EXISTS notes (name TEXT PRIMARY KEY, text TEXT, at TEXT);          -- the orchestrator's newest note, and when we last imported
CREATE TABLE IF NOT EXISTS session_files (       -- how far each session log has been read, so a refresh reads only what is new
  path TEXT PRIMARY KEY, offset INTEGER, head TEXT, usage TEXT, model TEXT);
CREATE INDEX IF NOT EXISTS attempts_ticket ON attempts (ticket_id, ended_at);
CREATE INDEX IF NOT EXISTS findings_attempt ON findings (attempt_id);
CREATE INDEX IF NOT EXISTS commits_ticket ON commits (ticket_id, at);
CREATE INDEX IF NOT EXISTS tokens_ticket ON token_usage (ticket_id);
