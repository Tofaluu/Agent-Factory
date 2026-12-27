SELECT kind, sum(seconds)::bigint AS seconds FROM activity WHERE session_id = %(id)s AND kind <> 'you' GROUP BY 1 ORDER BY 2 DESC
