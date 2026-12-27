-- The time spent on one ticket, by what the agents did.
SELECT kind, sum(seconds)::bigint AS seconds FROM worked WHERE ticket_id = %(id)s AND kind <> 'you' GROUP BY 1 ORDER BY 2 DESC
