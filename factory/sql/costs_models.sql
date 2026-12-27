SELECT s.tool, d.model, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output, sum(d.dollars) AS dollars, sum(d.unpriced)::bigint AS unpriced
FROM model_days d JOIN sessions s ON s.id = d.session_id WHERE d.day > %(today)s::date - %(days)s GROUP BY 1, 2 ORDER BY dollars DESC, new_input DESC LIMIT 10
