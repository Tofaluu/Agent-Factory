SELECT s.tool, s.work, count(DISTINCT s.id) AS sessions, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output
FROM sessions s JOIN session_days d ON d.session_id = s.id
WHERE s.ticket_id = %(id)s GROUP BY s.tool, s.work ORDER BY new_input DESC
