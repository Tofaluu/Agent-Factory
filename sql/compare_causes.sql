SELECT coalesce(l.cause, f.suggested_cause, 'none') AS cause, count(*) FILTER (WHERE a.day BETWEEN %(before_from)s AND %(before_to)s) AS before,
  count(*) FILTER (WHERE a.day BETWEEN %(after_from)s AND %(after_to)s) AS after
FROM findings f JOIN attempts a ON a.id = f.attempt_id LEFT JOIN cause_labels l ON l.finding_id = f.id GROUP BY 1 ORDER BY count(*) DESC
