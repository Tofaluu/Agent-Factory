-- Of the tickets whose first review came in a week, how many were approved at once?
WITH first_review AS (
  SELECT DISTINCT ON (ticket_id) ticket_id, outcome, day FROM attempts
  WHERE role = 'review' AND outcome IN ('approved', 'changes needed') ORDER BY ticket_id, ended_at, id)
SELECT date_trunc('week', day)::date AS week, count(*) AS tickets, count(*) FILTER (WHERE outcome = 'approved') AS at_once
FROM first_review WHERE day > %(today)s::date - %(days)s GROUP BY week ORDER BY week
