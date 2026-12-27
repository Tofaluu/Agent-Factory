-- The scripts and programs that took the most time, and how often each was started. "about": a good part of that time is an estimate.
SELECT name, count(*) AS times, sum(seconds)::bigint AS seconds, sum(seconds) FILTER (WHERE estimated) > 0.1 * sum(seconds) AS about
FROM runs WHERE day > %(today)s::date - %(days)s GROUP BY 1 HAVING sum(seconds) >= 60 ORDER BY 3 DESC LIMIT 12
