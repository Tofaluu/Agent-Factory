-- The commands that took the most time, by the scripts in them.
SELECT names, count(*) AS times, sum(seconds)::bigint AS seconds, count(*) FILTER (WHERE failed) AS failed FROM runs WHERE day > %(today)s::date - %(days)s GROUP BY 1 HAVING sum(seconds) >= 60 ORDER BY 3 DESC LIMIT 10
