-- The scripts and programs that took the most time, and how often each was started. "shared": started in a command with others, so its time is not known.
SELECT name, count(*) AS times, sum(seconds)::bigint AS seconds, count(*) FILTER (WHERE seconds IS NULL) AS shared
FROM runs WHERE day > %(today)s::date - %(days)s GROUP BY 1 HAVING sum(seconds) >= 60 ORDER BY 3 DESC LIMIT 12
