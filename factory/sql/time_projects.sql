-- The agents' time in each project's folder, for work without tickets.
SELECT folder AS id, sum(seconds)::bigint AS seconds, jsonb_object_agg(kind, seconds) AS kinds
FROM (SELECT s.folder, a.kind, sum(a.seconds)::bigint AS seconds FROM activity a JOIN sessions s ON s.id = a.session_id
  WHERE s.ticket_id IS NULL AND s.folder IS NOT NULL AND a.kind <> 'you' AND a.day > %(today)s::date - %(days)s GROUP BY 1, 2) w
GROUP BY 1 ORDER BY 2 DESC LIMIT 10
