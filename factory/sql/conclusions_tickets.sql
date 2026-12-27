-- Tickets that were sent back in this time, with the agents' work after the first review, and the problem that came back most.
WITH reviews AS (SELECT ticket_id, count(*) AS reviews, count(*) FILTER (WHERE outcome = 'changes needed') AS sent_back, min(ended_at) AS first, max(day) AS last
  FROM attempts WHERE role = 'review' AND outcome IN ('approved', 'changes needed') GROUP BY 1),
topics AS (SELECT DISTINCT ON (a.ticket_id) a.ticket_id, coalesce(f.suggested_topic, replace(f.name, '-', ' ')) AS topic, count(DISTINCT a.id) AS came_back
  FROM findings f JOIN attempts a ON a.id = f.attempt_id WHERE coalesce(f.suggested_topic, f.name) IS NOT NULL GROUP BY 1, 2 HAVING count(DISTINCT a.id) >= 2 ORDER BY 1, 3 DESC, 2)
SELECT r.ticket_id AS id, r.reviews, r.sent_back, p.topic, p.came_back, w.seconds, w.in_all
FROM reviews r LEFT JOIN topics p USING (ticket_id)
JOIN LATERAL (SELECT (sum(seconds) FILTER (WHERE day > %(today)s::date - %(days)s))::bigint AS seconds, sum(seconds)::bigint AS in_all
  FROM worked WHERE ticket_id = r.ticket_id AND kind <> 'you' AND started_at >= r.first) w ON true
WHERE r.sent_back >= 2 AND r.last > %(today)s::date - %(days)s AND w.seconds >= 600 ORDER BY w.seconds DESC, 1
