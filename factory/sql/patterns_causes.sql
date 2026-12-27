-- Why work was sent back. The reader's own reason counts before a suggested one.
SELECT coalesce(l.cause, f.suggested_cause, 'none') AS cause, count(*) AS findings, count(DISTINCT a.ticket_id) AS tickets, count(l.cause) AS yours,
  count(f.suggested_from) FILTER (WHERE l.cause IS NULL) AS guessed
FROM findings f JOIN attempts a ON a.id = f.attempt_id LEFT JOIN cause_labels l ON l.finding_id = f.id
WHERE a.day > %(today)s::date - %(days)s
GROUP BY 1 ORDER BY findings DESC
