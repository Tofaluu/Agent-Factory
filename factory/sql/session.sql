-- One conversation or helper, what it used in all, and who started it.
SELECT s.id, s.tool, s.agent, s.goal, s.work, s.model, s.folder, s.started_at, s.last_active, s.ticket_id, t.title, s.parent,
  coalesce(p.goal, p.agent) AS parent_name, u.*
FROM sessions s LEFT JOIN tickets t ON t.id = s.ticket_id LEFT JOIN sessions p ON p.id = s.parent
CROSS JOIN LATERAL (SELECT coalesce(sum(new_input), 0)::bigint AS new_input, coalesce(sum(reused_input), 0)::bigint AS reused_input, coalesce(sum(output), 0)::bigint AS output,
  coalesce(sum(dollars), 0) AS dollars, coalesce(sum(unpriced), 0)::bigint AS unpriced FROM session_days WHERE session_id = s.id) u
WHERE s.id = %(id)s
