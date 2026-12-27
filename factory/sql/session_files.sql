SELECT name, count(*) AS times, sum(seconds)::bigint AS seconds FROM activity WHERE session_id = %(id)s AND kind = 'write' AND name <> '' GROUP BY 1 ORDER BY 2 DESC, 3 DESC LIMIT 10
