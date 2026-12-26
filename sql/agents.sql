-- Who is at work: conversations whose log grew in the last ten minutes.
SELECT s.tool, s.agent, s.work, s.model, s.ticket_id, s.started_at, s.last_active FROM sessions s LEFT JOIN attempts a ON a.id = s.attempt_id
WHERE s.last_active > now() - interval '10 minutes' AND a.ended_at IS NULL          -- a turn that has its result is over
ORDER BY s.work <> 'coordinate', s.last_active DESC
