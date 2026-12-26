-- What the tokens went to. Work that names no ticket is kept apart instead of being shared out by a guess.
SELECT s.tool, CASE WHEN s.work = 'coordinate' THEN 'coordinating' WHEN s.ticket_id IS NULL THEN 'no ticket named' WHEN s.work = 'review' THEN 'reviewing'
    WHEN s.work = 'build' THEN 'building' ELSE 'on a ticket, kind unknown' END AS work,
  count(DISTINCT s.id) AS sessions, sum(d.new_input)::bigint AS new_input, sum(d.reused_input)::bigint AS reused_input, sum(d.output)::bigint AS output
FROM session_days d JOIN sessions s ON s.id = d.session_id
WHERE d.day > %(today)s::date - %(days)s GROUP BY 1, 2 ORDER BY new_input DESC
