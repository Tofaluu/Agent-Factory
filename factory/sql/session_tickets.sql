-- What a conversation about several tickets was divided into.
SELECT ticket_id AS id, t.title, folder, sum(new_input)::bigint AS new_input, sum(reused_input)::bigint AS reused_input, sum(output)::bigint AS output, sum(dollars) AS dollars, sum(unpriced)::bigint AS unpriced
FROM used LEFT JOIN tickets t ON t.id = ticket_id WHERE session_id = %(id)s GROUP BY 1, 2, 3 ORDER BY dollars DESC, new_input DESC LIMIT 10
