-- The scripts and programs that took the most time, and how often each was started.
SELECT r.name, count(*) AS times, sum(r.seconds)::bigint AS seconds, percentile_disc(0.5) WITHIN GROUP (ORDER BY r.seconds) AS usual, count(DISTINCT s.ticket_id) AS tickets
FROM runs r JOIN sessions s ON s.id = r.session_id WHERE r.day > %(today)s::date - %(days)s GROUP BY 1 HAVING sum(r.seconds) >= 60 ORDER BY 3 DESC LIMIT 12
