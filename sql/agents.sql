-- Who is at work: conversations whose log grew in the last ten minutes.
SELECT s.tool, s.agent, s.work, s.model, s.ticket_id, s.folder, s.started_at, s.last_active FROM sessions s LEFT JOIN attempts a ON a.id = s.attempt_id
WHERE s.last_active > now() - interval '10 minutes' AND a.ended_at IS NULL AND NOT s.finished
  AND s.id <> ALL (SELECT DISTINCT ON (tool, folder) id FROM sessions WHERE work = 'coordinate' ORDER BY tool, folder, last_active DESC)      -- those have their own list
ORDER BY s.work <> 'coordinate', s.last_active DESC
