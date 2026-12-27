SELECT d.tool, d.work, count(DISTINCT d.session_id) AS sessions, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output, sum(d.dollars) AS dollars, sum(d.unpriced)::bigint AS unpriced
FROM used d
WHERE d.ticket_id = %(id)s GROUP BY d.tool, d.work ORDER BY new_input DESC
