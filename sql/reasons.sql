-- Findings that nobody has given a reason yet, newest first.
SELECT f.id, f.name, f.summary, f.suggested_topic AS topic, NULL AS cause, false AS yours, NULL AS suggested_from, a.ticket_id, t.title, a.day
FROM findings f JOIN attempts a ON a.id = f.attempt_id JOIN tickets t ON t.id = a.ticket_id LEFT JOIN cause_labels l ON l.finding_id = f.id
WHERE l.cause IS NULL AND f.suggested_cause IS NULL ORDER BY a.ended_at DESC, f.position LIMIT 100
