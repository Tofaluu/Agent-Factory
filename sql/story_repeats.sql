-- The same problem in more than one review of a ticket: a sign that the ticket itself may be the problem.
SELECT coalesce(f.suggested_topic, replace(f.name, '-', ' ')) AS topic, count(DISTINCT f.attempt_id) AS reviews
FROM findings f JOIN attempts a ON a.id = f.attempt_id
WHERE a.ticket_id = %(id)s AND coalesce(f.suggested_topic, f.name) IS NOT NULL
GROUP BY topic HAVING count(DISTINCT f.attempt_id) > 1
ORDER BY reviews DESC, topic
