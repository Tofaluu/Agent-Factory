-- The scripts that were run most often, without those whose commands took hardly any time.
SELECT name, count(*) AS times FROM runs, unnest(names) AS name WHERE day > %(today)s::date - %(days)s GROUP BY 1 HAVING count(*) > 1 AND sum(seconds) >= 60 ORDER BY 2 DESC, 1 LIMIT 10
