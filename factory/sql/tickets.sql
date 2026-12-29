-- Every ticket and where it stands. The states are tried in order: the first that fits wins.
WITH last_verdict AS (
  SELECT DISTINCT ON (ticket_id) ticket_id, outcome FROM attempts
  WHERE role = 'review' AND outcome IN ('approved', 'changes needed')
  ORDER BY ticket_id, ended_at DESC, id DESC
), last_build AS (
  SELECT DISTINCT ON (ticket_id) ticket_id, outcome FROM attempts
  WHERE role = 'build' AND outcome IS NOT NULL
  ORDER BY ticket_id, coalesce(ended_at, started_at) DESC, id DESC
), running AS (
  SELECT DISTINCT ON (ticket_id) ticket_id, id, role, actor, started_at FROM attempts
  WHERE ended_at IS NULL AND started_at > now() - interval '90 minutes'
  ORDER BY ticket_id, started_at DESC
), reviews AS (
  SELECT ticket_id, count(*) AS reviews, count(*) FILTER (WHERE outcome = 'changes needed') AS sent_back,
    max(ended_at) FILTER (WHERE outcome = 'changes needed') AS sent_back_at FROM attempts
  WHERE role = 'review' AND outcome IN ('approved', 'changes needed') GROUP BY ticket_id
), work AS (
  SELECT ticket_id, max(at) AS last_seen FROM (
    SELECT ticket_id, at FROM commits
    UNION ALL SELECT ticket_id, coalesce(ended_at, started_at) FROM attempts
    UNION ALL SELECT id, file_changed FROM tickets) AS anything GROUP BY ticket_id
), history AS (
  SELECT ticket_id, min(at) AS first_commit, max(at) FILTER (WHERE is_merge) AS merged_at FROM commits GROUP BY ticket_id
)
SELECT t.id, t.title, CASE WHEN t.source LIKE 'https://%%' THEN t.source END AS link, t.source = 'commits' AS only_commits, t.status, t.main_status,
  CASE WHEN %(id)s::text IS NOT NULL OR t.status NOT LIKE 'done%%' THEN t.about END AS about, t.waits, t.assigned, t.reviewer, work.last_seen, history.first_commit, history.merged_at,
  coalesce(reviews.reviews, 0) AS reviews, coalesce(reviews.sent_back, 0) AS sent_back, reviews.sent_back_at,
  running.id AS running_id, running.role AS running_role, running.actor AS running_actor, running.started_at AS running_since,
  coalesce(split_part(t.main_status, ' ', 1) <> split_part(t.status, ' ', 1), false) AS disagrees,
  CASE
    WHEN t.status LIKE 'done%%' THEN 'done'
    WHEN running.role IS NOT NULL THEN 'running'
    WHEN t.status LIKE 'open%%' AND reviews.reviews IS NULL THEN 'not started'
    WHEN t.status ~* 'superseded|shelved' THEN 'set aside'
    WHEN t.status LIKE 'blocked: needs owner%%' THEN 'needs you'
    WHEN work.last_seen < now() - interval '3 days' THEN 'quiet'
    WHEN t.status LIKE 'blocked%%' THEN 'blocked'
    WHEN v.outcome = 'approved' THEN 'approved'
    WHEN v.outcome = 'changes needed' THEN 'sent back'
    WHEN b.outcome = 'blocked' THEN 'blocked'
    WHEN t.status LIKE 'review%%' THEN 'waiting for review'
    ELSE 'in progress'
  END AS state
FROM tickets t
LEFT JOIN last_verdict v ON v.ticket_id = t.id
LEFT JOIN last_build b ON b.ticket_id = t.id
LEFT JOIN running ON running.ticket_id = t.id
LEFT JOIN reviews ON reviews.ticket_id = t.id
LEFT JOIN work ON work.ticket_id = t.id
LEFT JOIN history ON history.ticket_id = t.id
WHERE %(id)s::text IS NULL OR t.id = %(id)s
ORDER BY work.last_seen DESC NULLS LAST, t.id
