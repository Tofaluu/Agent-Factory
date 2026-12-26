-- The newest main conversation of each tool: is it at work, or is it the reader's turn? Three minutes of rest, because an agent often goes on by itself.
SELECT DISTINCT ON (tool) id, tool, model, started_at, last_active,
  CASE WHEN finished AND last_active < now() - interval '3 minutes' THEN 'yours' WHEN NOT finished AND last_active < now() - interval '10 minutes' THEN 'silent' ELSE 'working' END AS state
FROM sessions WHERE work = 'coordinate' AND last_active > now() - interval '1 day' ORDER BY tool, last_active DESC
