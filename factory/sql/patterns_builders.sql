-- First reviews by who built it. Small numbers say little, so the page shows how many tickets each is based on.
WITH first_review AS (
  SELECT DISTINCT ON (r.ticket_id) r.ticket_id, r.outcome, r.day,
    (SELECT b.actor FROM attempts b WHERE b.ticket_id = r.ticket_id AND b.role = 'build' AND coalesce(b.ended_at, b.started_at) <= r.ended_at
     ORDER BY coalesce(b.ended_at, b.started_at) DESC LIMIT 1) AS builder
  FROM attempts r WHERE r.role = 'review' AND r.outcome IN ('approved', 'changes needed') ORDER BY r.ticket_id, r.ended_at, r.id)
SELECT coalesce(builder, 'not recorded') AS builder, count(*) AS tickets, count(*) FILTER (WHERE outcome = 'approved') AS at_once
FROM first_review WHERE day > %(today)s::date - %(days)s GROUP BY 1 ORDER BY tickets DESC
