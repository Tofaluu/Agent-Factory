"""The questions the pages ask, in SQL."""

# Where each ticket stands. The rules are in order: the first that fits wins.
TICKETS = """
WITH last_verdict AS (
  SELECT ticket_id, outcome, ended_at, row_number() OVER (PARTITION BY ticket_id ORDER BY ended_at DESC, id DESC) AS newest
  FROM attempts WHERE role = 'review' AND outcome IN ('approved', 'changes needed')),
last_build AS (
  SELECT ticket_id, outcome, row_number() OVER (PARTITION BY ticket_id ORDER BY coalesce(ended_at, started_at) DESC, id DESC) AS newest
  FROM attempts WHERE role = 'build' AND outcome IS NOT NULL),
running AS (
  SELECT ticket_id, role, actor, max(started_at) AS since FROM attempts
  WHERE ended_at IS NULL AND started_at > strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-90 minutes') GROUP BY ticket_id),
seen AS (
  SELECT ticket_id, max(at) AS at FROM (
    SELECT ticket_id, at FROM commits UNION ALL SELECT ticket_id, coalesce(ended_at, started_at) FROM attempts
    UNION ALL SELECT id, file_changed FROM tickets) GROUP BY ticket_id),
reviews AS (
  SELECT ticket_id, count(*) AS n, sum(outcome = 'changes needed') AS back FROM attempts
  WHERE role = 'review' AND outcome IN ('approved', 'changes needed') GROUP BY ticket_id),
merged AS (SELECT ticket_id, max(at) AS at FROM commits WHERE is_merge = 1 GROUP BY ticket_id)
SELECT t.id, t.title, t.status, t.main_status, t.assigned, t.reviewer, seen.at AS last_seen, merged.at AS merged_at,
  coalesce(reviews.n, 0) AS reviews, coalesce(reviews.back, 0) AS sent_back,
  running.role AS running_role, running.actor AS running_actor, running.since AS running_since,
  t.main_status IS NOT NULL AND t.main_status <> t.status AS disagrees,
  CASE
    WHEN t.status LIKE 'done%' THEN 'merged'
    WHEN running.role IS NOT NULL THEN 'running'
    WHEN t.status LIKE 'open%' AND seen.at IS NOT NULL AND reviews.n IS NULL THEN 'not started'
    WHEN t.status LIKE 'open%' AND reviews.n IS NULL THEN 'not started'
    WHEN seen.at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-3 days') THEN 'quiet'
    WHEN t.status LIKE 'blocked: needs owner%' THEN 'needs you'
    WHEN t.status LIKE 'blocked%' THEN 'blocked'
    WHEN v.outcome = 'approved' THEN 'approved'
    WHEN v.outcome = 'changes needed' THEN 'sent back'
    WHEN b.outcome = 'blocked' THEN 'blocked'
    WHEN t.status LIKE 'review%' THEN 'waiting for review'
    ELSE 'in progress' END AS state
FROM tickets t
LEFT JOIN last_verdict v ON v.ticket_id = t.id AND v.newest = 1
LEFT JOIN last_build b ON b.ticket_id = t.id AND b.newest = 1
LEFT JOIN running ON running.ticket_id = t.id
LEFT JOIN seen ON seen.ticket_id = t.id
LEFT JOIN reviews ON reviews.ticket_id = t.id
LEFT JOIN merged ON merged.ticket_id = t.id
"""

ONE = "SELECT * FROM (" + TICKETS + ") WHERE id = ?"
ATTEMPTS = "SELECT * FROM attempts WHERE ticket_id = ? ORDER BY coalesce(ended_at, started_at), id"
FINDINGS = "SELECT f.* FROM findings f JOIN attempts a ON a.id = f.attempt_id WHERE a.ticket_id = ? ORDER BY f.id"
FAILED = "SELECT c.* FROM check_results c JOIN attempts a ON a.id = c.attempt_id WHERE a.ticket_id = ? AND c.passed = 0"
COMMITS = "SELECT sha, at, subject, is_merge FROM commits WHERE ticket_id = ? ORDER BY at"

# The same problem in more than one review: the sign that the ticket itself may be the problem.
REPEATS = """
SELECT coalesce(f.topic, replace(f.name, '-', ' ')) AS topic, count(DISTINCT f.attempt_id) AS reviews
FROM findings f JOIN attempts a ON a.id = f.attempt_id
WHERE a.ticket_id = ? AND coalesce(f.topic, f.name) IS NOT NULL
GROUP BY 1 HAVING count(DISTINCT f.attempt_id) > 1 ORDER BY 2 DESC, 1"""

TOKENS = """
SELECT coalesce(role, 'unknown') AS role, count(*) AS sessions, sum(uncached) AS uncached, sum(cached) AS cached, sum(output) AS output
FROM token_usage WHERE ticket_id = ? GROUP BY 1 ORDER BY 3 DESC"""
