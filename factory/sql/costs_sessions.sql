-- The largest single conversations.
SELECT s.id, s.tool, s.agent, s.goal, s.work, s.model, s.ticket_id, s.started_at, max(d.day) AS last_day, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output
FROM session_days d JOIN sessions s ON s.id = d.session_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY s.id ORDER BY sum(d.new_input) + sum(d.reused_input) DESC LIMIT 8
