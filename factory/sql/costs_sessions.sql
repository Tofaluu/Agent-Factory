-- The largest single conversations.
-- The most by tokens and the most by dollars, because the page can show either.
SELECT * FROM (SELECT *, rank() OVER (ORDER BY new_input DESC) AS by_tokens, rank() OVER (ORDER BY dollars DESC) AS by_dollars FROM (
SELECT s.id, s.tool, s.agent, s.goal, s.work, s.model, s.ticket_id, s.started_at, max(d.day) AS last_day, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output, sum(d.dollars) AS dollars, sum(d.unpriced)::bigint AS unpriced
FROM session_days d JOIN sessions s ON s.id = d.session_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY s.id
) one) ranked WHERE by_tokens <= 10 OR by_dollars <= 10 ORDER BY dollars DESC, new_input DESC
