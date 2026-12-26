-- What the other questions leave out, so that the page can say it.
SELECT (SELECT count(*) FROM attempts a WHERE a.outcome = 'changes needed' AND NOT EXISTS (SELECT 1 FROM findings f WHERE f.attempt_id = a.id)) AS reviews_in_prose,
  (SELECT count(*) FROM tickets t WHERE t.status LIKE 'done%%' AND NOT EXISTS (SELECT 1 FROM attempts a WHERE a.ticket_id = t.id AND a.role = 'review' AND a.outcome = 'approved')) AS done_without_approval
