SELECT t.id, t.title, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output,
  coalesce(sum(d.new_input) FILTER (WHERE s.work = 'review'), 0)::bigint AS review_input,
  (SELECT count(*) FROM attempts r WHERE r.ticket_id = t.id AND r.role = 'review' AND r.outcome IN ('approved', 'changes needed') AND r.day > %(today)s::date - %(days)s) AS reviews
FROM session_days d JOIN sessions s ON s.id = d.session_id JOIN tickets t ON t.id = s.ticket_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY t.id, t.title ORDER BY new_input DESC LIMIT 15
