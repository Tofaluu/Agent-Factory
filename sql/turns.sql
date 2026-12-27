-- The newest main conversation of each tool in each project: is it at work, or is it the reader's turn? Three minutes of rest, because an agent often goes on by itself.
-- It is not the reader's turn while a helper is still at work or a command runs in the background: the agent goes on when those are done.
WITH RECURSIVE under AS (
  SELECT id AS top, id, finished, last_active, 0 AS depth FROM sessions WHERE work = 'coordinate' AND last_active > now() - interval '1 day'
  UNION SELECT u.top, s.id, s.finished, s.last_active, u.depth + 1 FROM sessions s JOIN under u ON s.parent = u.id WHERE u.depth < 5),
busy AS (SELECT DISTINCT top FROM under WHERE depth > 0 AND NOT finished AND last_active > now() - interval '20 minutes')
SELECT DISTINCT ON (tool, folder) s.id, tool, folder, model, started_at, last_active,
  CASE WHEN busy.top IS NOT NULL OR behind > now() THEN 'working'
       WHEN finished AND last_active < now() - interval '3 minutes' THEN 'yours'
       WHEN NOT finished AND last_active < now() - interval '10 minutes' THEN 'silent' ELSE 'working' END AS state
FROM sessions s LEFT JOIN busy ON busy.top = s.id WHERE work = 'coordinate' AND last_active > now() - interval '1 day' ORDER BY tool, folder, last_active DESC
