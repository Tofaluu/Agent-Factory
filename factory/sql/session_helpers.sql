SELECT s.id, s.tool, s.agent, s.goal, s.ticket_id, s.started_at, coalesce(sum(d.new_input), 0)::bigint AS new_input, coalesce(sum(d.reused_input), 0)::bigint AS reused_input, coalesce(sum(d.output), 0)::bigint AS output,
  coalesce(sum(d.dollars), 0) AS dollars, coalesce(sum(d.unpriced), 0)::bigint AS unpriced
FROM sessions s LEFT JOIN session_days d ON d.session_id = s.id WHERE s.parent = %(id)s GROUP BY s.id ORDER BY dollars DESC, new_input DESC
