-- Each command with a name, with who ran it and the ticket or project it was for.
SELECT r.names, r.held AS seconds, r.seconds AS took, r.failed, r.said, r.error, t.id AS ticket, t.title, CASE WHEN t.id IS NULL THEN nullif(coalesce(s.folder, a.place), '') END AS folder,
  s.tool, CASE WHEN s.work = 'coordinate' THEN s.tool ELSE s.agent END AS agent
FROM runs r JOIN sessions s ON s.id = r.session_id
LEFT JOIN LATERAL (SELECT place FROM activity WHERE session_id = r.session_id AND started_at <= r.started_at + interval '1 second' ORDER BY started_at DESC LIMIT 1) a ON true
LEFT JOIN tickets t ON t.id = coalesce(s.ticket_id, nullif(a.place, ''))
WHERE r.day > %(today)s::date - %(days)s AND cardinality(r.names) > 0
