-- What the reviews asked for.
SELECT f.id, f.summary, coalesce(f.suggested_topic, replace(f.name, '-', ' ')) AS topic, a.ticket_id, a.day FROM findings f JOIN attempts a ON a.id = f.attempt_id ORDER BY a.day DESC NULLS LAST LIMIT 5000
