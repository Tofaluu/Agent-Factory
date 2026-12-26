-- One row a ticket: how its first review went, and what it took to finish it.
WITH verdicts AS (SELECT * FROM attempts WHERE role = 'review' AND outcome IN ('approved', 'changes needed')),
first_review AS (SELECT DISTINCT ON (ticket_id) ticket_id, outcome, day FROM verdicts ORDER BY ticket_id, ended_at, id),
history AS (SELECT ticket_id, min(at) AS first_commit, max(at) FILTER (WHERE is_merge) AS merged_at FROM commits GROUP BY ticket_id),
used AS (SELECT s.ticket_id, sum(d.new_input)::bigint AS new_input FROM session_days d JOIN sessions s ON s.id = d.session_id WHERE s.ticket_id IS NOT NULL GROUP BY s.ticket_id)
SELECT t.id, f.day AS first_review, f.outcome = 'approved' AS at_once, h.first_commit, h.merged_at, used.new_input, (SELECT count(*) FROM verdicts v WHERE v.ticket_id = t.id) AS reviews
FROM tickets t LEFT JOIN first_review f ON f.ticket_id = t.id LEFT JOIN history h ON h.ticket_id = t.id LEFT JOIN used ON used.ticket_id = t.id
