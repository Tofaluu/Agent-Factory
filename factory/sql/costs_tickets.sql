-- The most by tokens and the most by dollars, because the page can show either.
SELECT * FROM (SELECT *, rank() OVER (ORDER BY new_input DESC) AS by_tokens, rank() OVER (ORDER BY dollars DESC) AS by_dollars FROM (
SELECT t.id, t.title, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output, sum(d.dollars) AS dollars, sum(d.unpriced)::bigint AS unpriced,
  coalesce(sum(d.new_input) FILTER (WHERE d.work = 'review'), 0)::bigint AS review_input, coalesce(sum(d.dollars) FILTER (WHERE d.work = 'review'), 0) AS review_dollars,
  (SELECT count(*) FROM attempts r WHERE r.ticket_id = t.id AND r.role = 'review' AND r.outcome IN ('approved', 'changes needed') AND r.day > %(today)s::date - %(days)s) AS reviews
FROM used d JOIN tickets t ON t.id = d.ticket_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY t.id, t.title
) one) ranked WHERE by_tokens <= 12 OR by_dollars <= 12 ORDER BY dollars DESC, new_input DESC
