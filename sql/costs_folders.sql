-- Work that has a folder of its own but no ticket. Folders of the same named work are one row.
SELECT min(folder) AS folder, n.name, count(DISTINCT folder) AS folders, count(DISTINCT session_id) AS sessions, sum(new_input)::bigint AS new_input, sum(reused_input)::bigint AS reused_input, sum(output)::bigint AS output
FROM used LEFT JOIN folder_names n USING (folder) WHERE folder IS NOT NULL AND day > %(today)s::date - %(days)s GROUP BY n.name, coalesce(n.name, folder) ORDER BY new_input DESC LIMIT 10
