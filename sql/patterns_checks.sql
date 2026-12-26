-- Automatic checks that failed, and how often it was only the clock.
SELECT replace(suite, 'tools/', '') AS suite, count(*) FILTER (WHERE NOT passed) AS failures, count(*) AS runs,
  count(*) FILTER (WHERE NOT passed AND reason LIKE 'timed out%%') AS timeouts,
  round(percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds)::numeric, 1)::float AS usual_seconds
FROM check_results GROUP BY suite HAVING count(*) FILTER (WHERE NOT passed) > 0 ORDER BY failures DESC, suite
