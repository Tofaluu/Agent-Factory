-- One ticket's turns in order, each with what the review found and which checks failed.
SELECT a.id, a.role, a.actor, a.round, a.started_at, a.ended_at, a.day, a.day_only, a.outcome,
  coalesce((SELECT jsonb_agg(jsonb_build_object('id', f.id, 'name', f.name, 'summary', f.summary, 'topic', f.suggested_topic,
                                               'cause', coalesce(l.cause, f.suggested_cause), 'yours', l.cause IS NOT NULL, 'suggested_from', f.suggested_from) ORDER BY f.position)
            FROM findings f LEFT JOIN cause_labels l ON l.finding_id = f.id WHERE f.attempt_id = a.id), '[]') AS findings,
  coalesce((SELECT jsonb_agg(jsonb_build_object('suite', c.suite, 'reason', c.reason) ORDER BY c.suite)
            FROM check_results c WHERE c.attempt_id = a.id AND NOT c.passed), '[]') AS failed
FROM attempts a WHERE a.ticket_id = %(id)s
ORDER BY coalesce(a.ended_at, a.started_at), a.id
