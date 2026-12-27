-- Automatic checks that failed, and how often it was only the clock.
-- A check that fails nearly every time that any fails, and hardly ever alone, only sums up the others, such as a "CI gate". It is left out.
WITH results AS (SELECT c.* FROM check_results c JOIN attempts a ON a.id = c.attempt_id WHERE a.day > %(today)s::date - %(days)s),
broken AS (SELECT attempt_id, count(*) AS n FROM results WHERE NOT passed GROUP BY 1),
together AS (SELECT c.suite, count(*) AS n, count(*) FILTER (WHERE b.n = 1) AS alone, (SELECT count(*) FROM broken) AS all_broken,
    (SELECT count(DISTINCT o.suite) FROM results o WHERE NOT o.passed) AS suites
  FROM results c JOIN broken b USING (attempt_id) WHERE NOT c.passed GROUP BY 1)
SELECT replace(suite, 'tools/', '') AS suite, count(*) FILTER (WHERE NOT passed) AS failures, count(*) AS runs,
  count(*) FILTER (WHERE NOT passed AND reason LIKE 'timed out%%') AS timeouts,
  round(percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds)::numeric, 1)::float AS usual_seconds
FROM results WHERE suite NOT IN (SELECT suite FROM together WHERE n >= 5 AND suites > 2 AND alone <= 0.05 * n AND n >= 0.8 * all_broken)
GROUP BY suite HAVING count(*) FILTER (WHERE NOT passed) > 0 ORDER BY failures DESC, suite
