-- The agents' time on each ticket, by what they did.
SELECT t.id, t.title, sum(w.seconds)::bigint AS seconds, jsonb_object_agg(w.kind, w.seconds) AS kinds
FROM (SELECT ticket_id, kind, sum(seconds)::bigint AS seconds FROM worked WHERE ticket_id IS NOT NULL AND kind <> 'you' AND day > %(today)s::date - %(days)s GROUP BY 1, 2) w
JOIN tickets t ON t.id = w.ticket_id GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 10
