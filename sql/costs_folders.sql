-- Work that has a folder of its own but no ticket.
SELECT folder, count(DISTINCT session_id) AS sessions, sum(new_input)::bigint AS new_input, sum(reused_input)::bigint AS reused_input, sum(output)::bigint AS output
FROM used WHERE folder IS NOT NULL AND day > %(today)s::date - %(days)s GROUP BY folder ORDER BY new_input DESC LIMIT 10
