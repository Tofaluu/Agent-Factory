-- Tickets where one problem came back in three or more reviews.
SELECT a.ticket_id AS id, t.title, coalesce(f.suggested_topic, replace(f.name, '-', ' ')) AS topic, count(DISTINCT a.id) AS reviews,
  (SELECT count(*) FROM attempts r WHERE r.ticket_id = a.ticket_id AND r.role = 'review' AND r.outcome IN ('approved', 'changes needed')) AS of_reviews
FROM findings f JOIN attempts a ON a.id = f.attempt_id JOIN tickets t ON t.id = a.ticket_id
WHERE coalesce(f.suggested_topic, f.name) IS NOT NULL
GROUP BY a.ticket_id, t.title, topic HAVING count(DISTINCT a.id) >= 3
ORDER BY reviews DESC, id
