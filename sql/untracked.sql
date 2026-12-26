-- Work of the last day that has folders but no ticket, one row for all folders that begin alike: US02-bench and US02-shadow are US02.
SELECT substring(folder FROM '^([A-Z]+-[0-9]+|[^-]+)') AS name, count(*) AS sessions, max(last_active) AS last_active,
  (array_agg(DISTINCT agent))[1:4] AS agents, count(DISTINCT agent) AS helpers
FROM sessions WHERE folder IS NOT NULL AND last_active > now() - interval '1 day' GROUP BY 1 ORDER BY 3 DESC LIMIT 6
