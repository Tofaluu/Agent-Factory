SELECT d.day, s.tool, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output, sum(d.dollars) AS dollars, sum(d.unpriced)::bigint AS unpriced
FROM session_days d JOIN sessions s ON s.id = d.session_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY d.day, s.tool ORDER BY d.day, s.tool
