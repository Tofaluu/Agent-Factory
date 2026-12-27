-- Every file that agents wrote, with the tickets it was for.
SELECT name, count(*) AS times, max(started_at) AS last, coalesce(array_agg(DISTINCT ticket_id) FILTER (WHERE ticket_id IS NOT NULL), '{}') AS tickets
FROM worked WHERE kind = 'write' AND name <> '' GROUP BY name ORDER BY last DESC LIMIT 5000
