-- The agents' time by day on this PC's calendar and by what they did.
SELECT a.day, a.kind, sum(a.seconds)::bigint AS seconds FROM activity a
WHERE a.kind <> 'you' AND a.day > %(today)s::date - %(days)s GROUP BY 1, 2 ORDER BY 1, 2
