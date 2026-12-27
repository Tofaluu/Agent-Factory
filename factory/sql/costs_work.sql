-- What the tokens went to. Work that touched no folder is kept apart instead of being shared out by a guess.
SELECT tool, CASE WHEN work = 'coordinate' THEN 'main conversations' WHEN ticket_id IS NULL AND folder IS NOT NULL THEN 'work without a ticket' WHEN ticket_id IS NULL THEN 'not connected'
    WHEN work = 'review' THEN 'reviewing' WHEN work = 'build' THEN 'building' ELSE 'helping on a ticket' END AS work,
  count(DISTINCT session_id) AS sessions, sum(new_input)::bigint AS new_input, sum(reused_input)::bigint AS reused_input, sum(output)::bigint AS output, sum(dollars) AS dollars, sum(unpriced)::bigint AS unpriced
FROM used WHERE day > %(today)s::date - %(days)s GROUP BY 1, 2 ORDER BY new_input DESC
