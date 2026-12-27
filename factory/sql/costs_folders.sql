-- Work that has a folder of its own but no ticket. Folders of the same named work are one row.
-- The most by tokens and the most by dollars, because the page can show either.
SELECT * FROM (SELECT *, rank() OVER (ORDER BY new_input DESC) AS by_tokens, rank() OVER (ORDER BY dollars DESC) AS by_dollars FROM (
SELECT min(folder) AS folder, n.name, count(DISTINCT folder) AS folders, count(DISTINCT session_id) AS sessions, sum(new_input)::bigint AS new_input, sum(reused_input)::bigint AS reused_input, sum(output)::bigint AS output, sum(dollars) AS dollars, sum(unpriced)::bigint AS unpriced
FROM used LEFT JOIN folder_names n USING (folder) WHERE folder IS NOT NULL AND day > %(today)s::date - %(days)s GROUP BY n.name, coalesce(n.name, folder)
) one) ranked WHERE by_tokens <= 10 OR by_dollars <= 10 ORDER BY dollars DESC, new_input DESC
